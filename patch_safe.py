import argparse
import os
import shutil
from pathlib import Path

import abe_allstars_currency_hack as editor


DEFAULT_VALUES = {
    "Lucky Coins": 50000,
    "Snoutlings": 1000000,
    "Friendship Essence": 50000,
}


def default_save_path():
    local_appdata = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    locallow = local_appdata.replace("Local", "LocalLow")
    return Path(locallow) / "Drippy Studios" / "All Stars" / "prefs" / "player"


def parse_args():
    parser = argparse.ArgumentParser(
        description="Safely patch ABE All Stars currency/resources. Dry-run by default."
    )
    parser.add_argument("--file", default=str(default_save_path()), help="Path to the player save file.")
    parser.add_argument("--apply", action="store_true", help="Actually write changes to the save file.")
    parser.add_argument("--resources", action="store_true", help="Also max existing resources, ingredients, and potions.")
    parser.add_argument("--lucky-coins", type=int, default=DEFAULT_VALUES["Lucky Coins"])
    parser.add_argument("--snoutlings", type=int, default=DEFAULT_VALUES["Snoutlings"])
    parser.add_argument("--friendship-essence", type=int, default=DEFAULT_VALUES["Friendship Essence"])
    return parser.parse_args()


def main():
    args = parse_args()
    save_path = Path(args.file)
    if not save_path.exists():
        raise SystemExit(f"Save file not found: {save_path}")

    values = {
        "Lucky Coins": args.lucky_coins,
        "Snoutlings": args.snoutlings,
        "Friendship Essence": args.friendship_essence,
    }

    target_path = save_path
    temp_path = None
    if not args.apply:
        temp_path = save_path.with_name(save_path.name + ".dryrun")
        shutil.copy2(save_path, temp_path)
        target_path = temp_path
        print(f"DRY RUN: writing test copy only: {target_path}")

    before = len(editor.load_save(str(target_path)))
    editor.patch_currency(str(target_path), values)
    patched_resources = 0
    if args.resources:
        patched_resources += editor.patch_max_resources(str(target_path), editor.RESOURCE_KEYS)
        patched_resources += editor.patch_max_resources(str(target_path), editor.INGREDIENT_KEYS)
        patched_resources += editor.patch_max_resources(str(target_path), editor.POTION_KEYS)
    after = len(editor.load_save(str(target_path)))

    if before != after:
        raise SystemExit(f"Refusing result: decoded save size changed from {before} to {after}.")

    print(f"Currency patched: {values}")
    if args.resources:
        print(f"Inventory entries patched: {patched_resources}")
    if args.apply:
        print("Applied to real save. A timestamped backup was created in ./backups.")
    else:
        print("No real save changes made. Re-run with --apply when ready.")
        if temp_path:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
