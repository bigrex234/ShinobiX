import re
from pathlib import Path
import pandas as pd

STAT_FIELDS = {
    "Attack": "attack_1_to_10_editorial",
    "Speed": "speed_1_to_10_editorial",
    "Durability": "durability_1_to_10_editorial",
    "Intelligence": "intelligence_1_to_10_editorial",
    "Hax": "hax_ability_1_to_10_editorial",
    "Chakra / stamina": "chakra_stamina_1_to_10_editorial",
}

def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")

class CharacterService:
    def __init__(self, path):
        self.path = path
        self.reload()

    def reload(self):
        self.df = pd.read_csv(self.path).fillna("")
        if "image_url" not in self.df:
            self.df["image_url"] = ""
        self.df["slug"] = self.df["character_name"].apply(slugify)
        duplicate_names = self.df["character_name"].duplicated(keep=False)
        self.df["display_name"] = self.df["character_name"]
        for name in self.df.loc[duplicate_names, "character_name"].unique():
            indexes = self.df.index[self.df["character_name"] == name]
            for index in indexes:
                series = str(self.df.at[index, "series_arc"]).strip()
                suffix = slugify(series)
                self.df.at[index, "slug"] = f"{self.df.at[index, 'slug']}-{suffix}" if suffix else self.df.at[index, "slug"]
                self.df.at[index, "display_name"] = f"{name} ({series})" if series else name

    @staticmethod
    def number(value):
        try:
            return float(value)
        except (ValueError, TypeError):
            return 0.0

    def record(self, row):
        item = row.to_dict()
        for k, v in list(item.items()):
            if pd.isna(v):
                item[k] = ""
            elif hasattr(v, "item"):
                item[k] = v.item()
        image_url = str(item.get("image_url") or "").strip()
        if image_url.startswith("/static/"):
            project_root = Path(self.path).resolve().parents[1]
            if not (project_root / image_url.lstrip("/")).is_file():
                image_url = ""
        item["portrait"] = image_url or f"/portrait/{item['slug']}.svg"
        item["stats"] = {label: self.number(item.get(field)) for label, field in STAT_FIELDS.items()}
        item["overall_score"] = self.number(item.get("overall_power_1_to_10_editorial"))
        return item

    def all(self):
        return [self.record(r) for _, r in self.df.iterrows()]

    def ranked(self):
        f = self.df.copy()
        f["_score"] = pd.to_numeric(f["overall_power_1_to_10_editorial"], errors="coerce").fillna(0)
        f = f.sort_values(["_score", "character_name"], ascending=[False, True])
        return [self.record(r) for _, r in f.iterrows()]

    def get(self, slug):
        f = self.df[self.df.slug == slug]
        return self.record(f.iloc[0]) if len(f) else None

    def get_by_name(self, name):
        f = self.df[self.df.display_name.str.lower() == name.lower()]
        if len(f):
            return self.record(f.iloc[0])
        f = self.df[self.df.character_name.str.lower() == name.lower()]
        if not len(f):
            return None
        f = f.assign(_score=pd.to_numeric(f["overall_power_1_to_10_editorial"], errors="coerce").fillna(0))
        return self.record(f.sort_values("_score", ascending=False).iloc[0])

    def unique(self, col):
        return sorted({str(x) for x in self.df[col] if str(x).strip()})

    def filter(self, q="", series="", tier="", role="", sort="power"):
        f = self.df.copy()
        if q:
            mask = f.astype(str).apply(lambda c: c.str.contains(re.escape(q), case=False, na=False)).any(axis=1)
            f = f[mask]
        for col, val in [("series_arc", series), ("suggested_power_tier", tier), ("role", role)]:
            if val:
                f = f[f[col] == val]
        if sort == "name":
            f = f.sort_values("character_name")
        else:
            col = {"speed": "speed_1_to_10_editorial", "attack": "attack_1_to_10_editorial"}.get(sort, "overall_power_1_to_10_editorial")
            f = f.assign(_sort=pd.to_numeric(f[col], errors="coerce").fillna(0)).sort_values("_sort", ascending=False)
        return [self.record(r) for _, r in f.iterrows()]

    def update_image(self, slug, image_path):
        matches = self.df.index[self.df["slug"] == slug].tolist()
        if not matches:
            return False
        self.df.at[matches[0], "image_url"] = image_path
        self.df.drop(columns=["slug", "display_name"], errors="ignore").to_csv(self.path, index=False)
        self.reload()
        return True

    def clear_image(self, slug):
        return self.update_image(slug, "")

    def portrait_status(self):
        items = self.all()
        root = Path(self.path).resolve().parents[1]
        for item in items:
            path = str(item.get("image_url") or "").strip()
            target = root / path.lstrip("/") if path.startswith("/static/") else None
            item["has_custom_portrait"] = bool(target and target.is_file())
        return items

    def related(self, char, limit=4):
        f = self.df[self.df.slug != char["slug"]]
        f = f[f.series_arc == char["series_arc"]]
        if f.empty:
            f = self.df[self.df.slug != char["slug"]]
        f = f.assign(_sort=pd.to_numeric(f["overall_power_1_to_10_editorial"], errors="coerce").fillna(0))
        return [self.record(r) for _, r in f.sort_values("_sort", ascending=False).head(limit).iterrows()]
