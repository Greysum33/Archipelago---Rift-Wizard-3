"""Minimal Archipelago network client built only on the Python standard library.

The game ships a frozen Python without the `websockets` package, so this implements the small part of
RFC 6455 that the Archipelago server needs, plus the Archipelago handshake.  All networking happens on
a daemon thread; the game thread talks to it through two queues and never blocks.
"""
import base64
import hashlib
import json
import os
import queue
import random
import socket
import ssl
import struct
import threading
import time
import zlib

GAME_NAME = "Rift Wizard 3"
DEFAULT_PORT = 38281
CLIENT_VERSION = {"major": 0, "minor": 6, "build": 0, "class": "Version"}
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

CLIENT_GOAL = 30


class ConnectionClosed(Exception):
	pass


class WebSocket(object):
	"""A blocking-with-timeout websocket client. Text frames only, no extensions."""

	def __init__(self, host, port, use_ssl, timeout=8.0):
		self.host = host
		self.port = port
		self.use_ssl = use_ssl
		self.buffer = bytearray()
		self.fragments = []
		self.fragment_compressed = False
		self.closed = False
		self.inflater = None          # set when the server agrees to permessage-deflate
		self.inflate_per_message = False

		raw = socket.create_connection((host, port), timeout=timeout)
		try:
			raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
			if use_ssl:
				context = ssl.create_default_context()
				raw = context.wrap_socket(raw, server_hostname=host)
			self.sock = raw
			self._handshake()
		except Exception:
			try: raw.close()
			except Exception: pass
			raise

	def _handshake(self):
		key = base64.b64encode(os.urandom(16)).decode("ascii")
		host_header = self.host if self.port in (80, 443) else "%s:%d" % (self.host, self.port)
		request = (
			"GET / HTTP/1.1\r\n"
			"Host: %s\r\n"
			"Upgrade: websocket\r\n"
			"Connection: Upgrade\r\n"
			"Sec-WebSocket-Key: %s\r\n"
			"Sec-WebSocket-Version: 13\r\n"
			"Sec-WebSocket-Extensions: permessage-deflate; client_max_window_bits\r\n"
			"User-Agent: RW3-Archipelago\r\n"
			"\r\n"
		) % (host_header, key)
		self.sock.sendall(request.encode("ascii"))

		response = bytearray()
		while b"\r\n\r\n" not in response:
			chunk = self.sock.recv(4096)
			if not chunk: raise ConnectionClosed("server closed the connection during the handshake")
			response.extend(chunk)
			if len(response) > 65536: raise ConnectionClosed("oversized handshake response")
		head, _, rest = bytes(response).partition(b"\r\n\r\n")
		lines = head.decode("latin-1").split("\r\n")
		status = lines[0].split(" ")
		if len(status) < 2 or status[1] != "101":
			raise ConnectionClosed("not a websocket server (%s)" % lines[0][:80])
		headers = {}
		for line in lines[1:]:
			name, _, value = line.partition(":")
			headers[name.strip().lower()] = value.strip()
		expected = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
		if headers.get("sec-websocket-accept") != expected:
			raise ConnectionClosed("bad websocket accept key")
		extensions = headers.get("sec-websocket-extensions", "").lower()
		if "permessage-deflate" in extensions:
			# We only ever inflate: outgoing frames stay uncompressed, which the extension allows.
			self.inflater = zlib.decompressobj(-zlib.MAX_WBITS)
			self.inflate_per_message = "server_no_context_takeover" in extensions
		self.buffer.extend(rest)

	def _send_frame(self, opcode, payload):
		header = bytearray([0x80 | opcode])
		n = len(payload)
		if n < 126: header.append(0x80 | n)
		elif n < 65536:
			header.append(0x80 | 126)
			header.extend(struct.pack("!H", n))
		else:
			header.append(0x80 | 127)
			header.extend(struct.pack("!Q", n))
		mask = os.urandom(4)
		header.extend(mask)
		if n:
			repeated = (mask * (n // 4 + 1))[:n]
			masked = (int.from_bytes(payload, "big") ^ int.from_bytes(repeated, "big")).to_bytes(n, "big")
		else: masked = b""
		self.sock.settimeout(8.0)
		self.sock.sendall(bytes(header) + masked)

	def send_text(self, text):
		self._send_frame(0x1, text.encode("utf-8"))

	def close(self):
		if self.closed: return
		self.closed = True
		try: self._send_frame(0x8, b"")
		except Exception: pass
		try: self.sock.close()
		except Exception: pass

	def _parse_frame(self):
		"""Pop one complete frame off the buffer, or return None if more bytes are needed."""
		buf = self.buffer
		if len(buf) < 2: return None
		b0, b1 = buf[0], buf[1]
		masked = bool(b1 & 0x80)
		length = b1 & 0x7F
		pos = 2
		if length == 126:
			if len(buf) < 4: return None
			length = struct.unpack("!H", bytes(buf[2:4]))[0]
			pos = 4
		elif length == 127:
			if len(buf) < 10: return None
			length = struct.unpack("!Q", bytes(buf[2:10]))[0]
			pos = 10
		mask = None
		if masked:
			if len(buf) < pos + 4: return None
			mask = bytes(buf[pos:pos + 4])
			pos += 4
		if len(buf) < pos + length: return None
		payload = bytes(buf[pos:pos + length])
		del buf[:pos + length]
		if mask and length:
			repeated = (mask * (length // 4 + 1))[:length]
			payload = (int.from_bytes(payload, "big") ^ int.from_bytes(repeated, "big")).to_bytes(length, "big")
		return (bool(b0 & 0x80), b0 & 0x0F, payload, bool(b0 & 0x40))

	def _finish_message(self, payload, compressed):
		if compressed:
			if self.inflater is None: raise ConnectionClosed("compressed frame without negotiated compression")
			payload = self.inflater.decompress(payload + b"\x00\x00\xff\xff")
			if self.inflate_per_message: self.inflater = zlib.decompressobj(-zlib.MAX_WBITS)
		return payload.decode("utf-8", "replace")

	def poll(self, timeout):
		"""Wait up to `timeout` seconds for data and return the list of complete text messages received."""
		messages = []
		self.sock.settimeout(timeout)
		try:
			chunk = self.sock.recv(65536)
			if not chunk: raise ConnectionClosed("connection closed by the server")
			self.buffer.extend(chunk)
		except socket.timeout:
			pass
		except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
			pass
		except ssl.SSLError as exc:
			if "timed out" not in str(exc): raise

		while True:
			frame = self._parse_frame()
			if frame is None: break
			fin, opcode, payload, compressed = frame
			if opcode == 0x8:
				raise ConnectionClosed("connection closed by the server")
			elif opcode == 0x9:
				self._send_frame(0xA, payload)
			elif opcode == 0xA:
				pass
			elif opcode in (0x1, 0x2):
				if fin: messages.append(self._finish_message(payload, compressed))
				else:
					self.fragments = [payload]
					self.fragment_compressed = compressed
			elif opcode == 0x0:
				self.fragments.append(payload)
				if fin:
					messages.append(self._finish_message(b"".join(self.fragments), self.fragment_compressed))
					self.fragments = []
		return messages


def parse_address(address):
	"""Returns a list of (host, port, use_ssl) attempts for a user supplied address."""
	address = (address or "").strip()
	schemes = None
	lowered = address.lower()
	if lowered.startswith("wss://"):
		schemes = [True]
		address = address[6:]
	elif lowered.startswith("ws://"):
		schemes = [False]
		address = address[5:]
	address = address.split("/")[0]
	if address.startswith("/connect "): address = address[9:]
	host, port = address, DEFAULT_PORT
	if address.count(":") == 1:
		host, _, port_text = address.partition(":")
		try: port = int(port_text)
		except ValueError: port = DEFAULT_PORT
	host = host.strip() or "localhost"
	if schemes is None:
		# Hosted rooms use TLS, self hosted ones usually do not; try the likely one first.
		local = host in ("localhost", "::1") or host.replace(".", "").isdigit()
		schemes = [False, True] if local else [True, False]
	return [(host, port, use_ssl) for use_ssl in schemes]


class APClient(object):
	"""Owns the network thread. Read `events` from the game thread; call `send` to queue packets."""

	def __init__(self, address, slot, password, cache_dir, client_uuid, tags=None, log=None):
		self.address = address
		self.slot = slot
		self.password = password or ""
		self.cache_dir = cache_dir
		self.uuid = client_uuid
		self.tags = list(tags or [])
		self.log = log or (lambda msg: None)

		self.events = queue.Queue()
		self.outbox = queue.Queue()
		self.stop_event = threading.Event()
		self.status = "connecting"
		self.connected = False
		self.reconnect = True

		self.room_info = {}
		self.players = {}      # slot -> alias
		self.slot_games = {}   # slot -> game
		self.item_names = {}   # game -> {id: name}
		self.location_names = {}
		self.my_slot = None
		self.my_team = 0

		self.thread = threading.Thread(target=self._run, name="RW3-Archipelago", daemon=True)
		self.thread.start()

	# ---------------------------------------------------------- game thread

	def send(self, packet):
		self.outbox.put(packet)

	def stop(self):
		self.reconnect = False
		self.stop_event.set()

	# ------------------------------------------------------- network thread

	def _emit(self, kind, *args):
		self.events.put((kind,) + args)

	def _run(self):
		delay = 2.0
		while not self.stop_event.is_set():
			self.status = "connecting"
			ws = None
			try:
				ws = self._open()
				self._session(ws)
			except Exception as exc:
				reason = str(exc) or exc.__class__.__name__
				self.log("connection ended: %s" % reason)
				self._emit("disconnected", reason)
			finally:
				was_connected = self.connected
				self.connected = False
				if ws: ws.close()
			if not self.reconnect: break
			self.status = "reconnecting"
			delay = 2.0 if was_connected else min(delay * 1.5, 30.0)
			self.stop_event.wait(delay)
		self.status = "stopped"

	def _open(self):
		last_error = None
		for host, port, use_ssl in parse_address(self.address):
			try:
				ws = WebSocket(host, port, use_ssl)
				self.log("connected to %s:%d (%s)" % (host, port, "wss" if use_ssl else "ws"))
				return ws
			except Exception as exc:
				last_error = exc
		raise ConnectionClosed("could not reach %s (%s)" % (self.address, last_error))

	def _send_now(self, ws, packets):
		ws.send_text(json.dumps(packets, separators=(",", ":")))

	def _session(self, ws):
		while not self.stop_event.is_set():
			pending = []
			try:
				while True: pending.append(self.outbox.get_nowait())
			except queue.Empty:
				pass
			if pending:
				if self.connected: self._send_now(ws, pending)
				else:
					for packet in pending: self.outbox.put(packet)  # keep until we are authenticated

			for message in ws.poll(0.05 if self.connected else 0.2):
				for packet in json.loads(message):
					self._handle(ws, packet)

	# ------------------------------------------------------------ protocol

	def _cache_path(self, checksum):
		safe = "".join(c for c in str(checksum) if c.isalnum())
		if not safe: return None
		return os.path.join(self.cache_dir, safe + ".json")

	def _load_package(self, game, package):
		self.item_names[game] = {int(v): k for k, v in package.get("item_name_to_id", {}).items()}
		self.location_names[game] = {int(v): k for k, v in package.get("location_name_to_id", {}).items()}

	def _send_connect(self, ws):
		self._send_now(ws, [{
			"cmd": "Connect",
			"game": GAME_NAME,
			"name": self.slot,
			"password": self.password,
			"uuid": self.uuid,
			"version": CLIENT_VERSION,
			"items_handling": 0b111,
			"tags": self.tags,
			"slot_data": True,
		}])

	def _handle(self, ws, packet):
		cmd = packet.get("cmd")
		if cmd == "RoomInfo":
			self.room_info = packet
			missing = []
			for game, checksum in (packet.get("datapackage_checksums") or {}).items():
				path = self._cache_path(checksum)
				loaded = False
				if path and os.path.exists(path):
					try:
						with open(path, "r", encoding="utf-8") as f: self._load_package(game, json.load(f))
						loaded = True
					except Exception:
						loaded = False
				if not loaded: missing.append(game)
			if missing: self._send_now(ws, [{"cmd": "GetDataPackage", "games": missing}])
			self._send_connect(ws)

		elif cmd == "DataPackage":
			for game, package in ((packet.get("data") or {}).get("games") or {}).items():
				self._load_package(game, package)
				path = self._cache_path(package.get("checksum"))
				if not path: continue
				try:
					os.makedirs(self.cache_dir, exist_ok=True)
					with open(path, "w", encoding="utf-8") as f: json.dump(package, f)
				except Exception as exc:
					self.log("could not cache data package for %s: %s" % (game, exc))

		elif cmd == "Connected":
			self.my_slot = packet.get("slot")
			self.my_team = packet.get("team", 0)
			self._update_players(packet.get("players") or [])
			for slot, info in (packet.get("slot_info") or {}).items():
				self.slot_games[int(slot)] = info.get("game")
			self.connected = True
			self.status = "connected"
			self._emit("connected", {
				"seed_name": self.room_info.get("seed_name", "unknown"),
				"slot": self.my_slot,
				"team": self.my_team,
				"slot_data": packet.get("slot_data") or {},
				"checked_locations": list(packet.get("checked_locations") or []),
				"missing_locations": list(packet.get("missing_locations") or []),
			})

		elif cmd == "ConnectionRefused":
			errors = packet.get("errors") or ["unknown error"]
			self.reconnect = False
			self.status = "refused"
			self._emit("refused", errors)
			raise ConnectionClosed("connection refused: %s" % ", ".join(errors))

		elif cmd == "ReceivedItems":
			self._emit("items", packet.get("index", 0), [int(i["item"]) for i in packet.get("items") or []])

		elif cmd == "RoomUpdate":
			if "players" in packet: self._update_players(packet["players"])
			if "checked_locations" in packet: self._emit("checked", list(packet["checked_locations"]))

		elif cmd == "PrintJSON":
			text = self._render(packet)
			if text: self._emit("print", text, packet.get("type", ""))

		elif cmd == "Bounced":
			if "DeathLink" in (packet.get("tags") or []):
				self._emit("deathlink", packet.get("data") or {})

		elif cmd == "InvalidPacket":
			self.log("server rejected a packet: %s" % packet.get("text"))

	def _update_players(self, players):
		for p in players:
			if p.get("team", 0) == self.my_team:
				self.players[int(p["slot"])] = p.get("alias") or p.get("name") or "Player %s" % p["slot"]

	def _render(self, packet):
		kind = packet.get("type", "")
		if kind == "ItemSend":
			item = packet.get("item") or {}
			if self.my_slot not in (packet.get("receiving"), item.get("player")): return None
		elif kind in ("Join", "Part", "Tutorial", "TagsChanged", "CommandResult", "AdminCommandResult"):
			return None
		parts = []
		for part in packet.get("data") or []:
			ptype = part.get("type", "text")
			text = str(part.get("text", ""))
			try:
				if ptype == "player_id":
					text = self.players.get(int(text), "Player " + text)
				elif ptype == "item_id":
					game = self.slot_games.get(int(part.get("player", 0)))
					text = self.item_names.get(game, {}).get(int(text), "Item " + text)
				elif ptype == "location_id":
					game = self.slot_games.get(int(part.get("player", 0)))
					text = self.location_names.get(game, {}).get(int(text), "Location " + text)
			except (TypeError, ValueError):
				pass
			parts.append(text)
		return "".join(parts)


def make_uuid():
	return "%032x" % random.getrandbits(128)
