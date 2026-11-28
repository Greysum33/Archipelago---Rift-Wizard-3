"""Package the apworld and the mod into dist/.  Usage: py tools/build.py"""
import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")


def zip_tree(src: str, dest: str, arc_root: str) -> None:
	with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
		for folder, dirs, files in os.walk(src):
			dirs[:] = [d for d in dirs if d not in ("__pycache__", "saves", "cache")]
			for name in sorted(files):
				if name.endswith(".pyc") or name in ("ap_config.json", "ap_log.txt"):
					continue
				full = os.path.join(folder, name)
				rel = os.path.relpath(full, src).replace(os.sep, "/")
				zf.write(full, f"{arc_root}/{rel}")
	print("wrote", dest)


if __name__ == "__main__":
	os.makedirs(DIST, exist_ok=True)
	zip_tree(os.path.join(ROOT, "apworld", "rift_wizard_3"), os.path.join(DIST, "rift_wizard_3.apworld"), "rift_wizard_3")
	zip_tree(os.path.join(ROOT, "mod", "Archipelago"), os.path.join(DIST, "RW3-Archipelago-mod.zip"), "Archipelago")

	# A clean mod folder for the in-game Workshop uploader, which uploads the whole folder as it is.
	workshop = os.path.join(ROOT, "workshop", "Archipelago")
	shutil.rmtree(workshop, ignore_errors=True)
	os.makedirs(workshop)
	with zipfile.ZipFile(os.path.join(DIST, "RW3-Archipelago-mod.zip")) as zf:
		for name in zf.namelist():
			if name.endswith("/"): continue
			dest = os.path.join(ROOT, "workshop", *name.split("/"))
			os.makedirs(os.path.dirname(dest), exist_ok=True)
			with open(dest, "wb") as f: f.write(zf.read(name))
	print("wrote", workshop)
