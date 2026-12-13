"""Food section data and calculations (no Flet). Everything is kept in nutrition.json in the user's
data folder, apart from the money data. Sync and backups carry it along; switching the section off
keeps it."""

from __future__ import annotations

import json
import math
import os
import statistics
import time
from datetime import date, datetime, timedelta
from datetime import time as day_time
from typing import Any, Dict, List, Optional, Tuple

from nutrition_foods import BASIC_FOODS
from storage import next_id, write_atomic

FILE = "nutrition.json"
MEALS = ("breakfast", "lunch", "dinner", "snack")
MACROS = ("kcal", "protein", "carbs", "fat")
MAX_PORTIONS = 14
_LANG_COLUMN = {"en": 1, "et": 2, "ru": 3}


# Meals and snacks bought ready, for quick add: emoji, name in en, et, ru, then a typical portion as kcal, protein, carbs, fat.
# The figures are rounded from restaurant menus and calorie databases, which differ a lot between places.
EATING_OUT = (
    ("🍔🥤", "Fast food burger meal with drink", "Kiirtoidu burgerieine joogiga", "Бургер-меню с напитком", 1100, 30, 145, 45),
    ("🍔🍟", "Restaurant burger with fries", "Restorani burger friikartulitega", "Бургер с картофелем фри в ресторане", 1200, 52, 95, 65),
    ("🍔", "Big burger, no sides", "Suur burger lisanditeta", "Большой бургер без гарнира", 560, 25, 45, 30),
    ("🍟", "French fries, medium", "Friikartulid, keskmine", "Картофель фри, средний", 320, 4, 43, 15),
    ("🍗", "Chicken nuggets, 6 pcs", "Kananagitsad, 6 tk", "Куриные наггетсы, 6 шт.", 250, 14, 15, 15),
    ("🌭", "Hot dog", "Hot dog", "Хот-дог", 400, 13, 35, 23),
    ("🥪🍗", "Shop sandwich, chicken", "Poe võileib kanaga", "Сэндвич с курицей из магазина", 380, 24, 38, 14),
    ("🥪🧀", "Shop sandwich, ham and cheese", "Poe võileib singi ja juustuga", "Сэндвич с ветчиной и сыром", 400, 20, 36, 19),
    ("🥪🥚", "Shop sandwich, egg", "Poe võileib munaga", "Сэндвич с яйцом", 400, 15, 35, 21),
    ("🥪🐟", "Shop sandwich, tuna", "Poe võileib tuunikalaga", "Сэндвич с тунцом", 380, 20, 38, 16),
    ("🥖", "Filled baguette", "Täidetud baguette", "Багет с начинкой", 550, 25, 62, 22),
    ("🥟🥩", "Meat bun, 1 pc", "Lihapirukas, 1 tk", "Пирожок с мясом, 1 шт.", 260, 9, 28, 12),
    ("🥟🥬", "Cabbage bun, 1 pc", "Kapsapirukas, 1 tk", "Пирожок с капустой, 1 шт.", 210, 5, 30, 8),
    ("🥟🍳", "Fried meat bun, 1 pc", "Praetud lihapirukas, 1 tk", "Жареный пирожок с мясом, 1 шт.", 300, 9, 30, 16),
    ("🥐🧀", "Ham and cheese pastry, 1 pc", "Singi-juustu saiake, 1 tk", "Слойка с ветчиной и сыром, 1 шт.", 330, 10, 27, 20),
    ("🥐🍓", "Sweet filled bun, 1 pc", "Magus saiake, 1 tk", "Сладкая булочка с начинкой, 1 шт.", 320, 6, 50, 11),
    ("🥙", "Kebab in pita or wrap", "Kebab pitas või rullis", "Кебаб в пите или лаваше", 700, 32, 60, 33),
    ("🥙🍟", "Kebab box with fries", "Kebabikarp friikartulitega", "Кебаб с картофелем фри в коробке", 1000, 40, 90, 52),
    ("🌯", "Chicken burrito", "Kanaburrito", "Буррито с курицей", 1000, 55, 105, 38),
    ("🍕🍅", "Pizza margherita, whole 30 cm", "Margherita pitsa, terve 30 cm", "Пицца «Маргарита», целая 30 см", 900, 35, 115, 32),
    ("🍕🥓", "Meat pizza, whole 30 cm", "Lihapitsa, terve 30 cm", "Мясная пицца, целая 30 см", 1150, 45, 115, 52),
    ("🍕", "Pizza, 1 slice", "Pitsa, 1 viil", "Пицца, 1 кусок", 270, 11, 30, 11),
    ("🍝🥓", "Pasta carbonara", "Pasta carbonara", "Паста карбонара", 1050, 40, 85, 60),
    ("🍝🍅", "Pasta bolognese", "Pasta bolognese", "Паста болоньезе", 750, 35, 85, 30),
    ("🥗", "Chicken Caesar salad", "Caesari salat kanaga", "Салат «Цезарь» с курицей", 700, 45, 25, 45),
    ("🍛", "Chicken curry with rice", "Kanakarri riisiga", "Курица карри с рисом", 1000, 43, 110, 42),
    ("🥡", "Pad thai", "Pad thai", "Пад-тай", 850, 30, 100, 32),
    ("🍜", "Ramen", "Ramen", "Рамен", 600, 32, 70, 18),
    ("🍣", "Sushi, 8 pieces", "Sushi, 8 tk", "Суши, 8 шт.", 350, 12, 55, 8),
    ("🥩🍟", "Steak with fries", "Praad friikartulitega", "Стейк с картофелем фри", 1000, 60, 70, 55),
    ("🐟🍟", "Fish and chips", "Kala ja friikartulid", "Рыба с картофелем фри", 900, 35, 80, 47),
    ("🍰", "Cheesecake, 1 slice", "Toorjuustukook, 1 viil", "Чизкейк, 1 кусок", 500, 7, 40, 33),
)
EATING_OUT_MARGIN = 1.1  # better to count a little too much than too little; protein is not raised


def eating_out(lang: str) -> List[Dict[str, Any]]:
    """The presets in ``lang``, with the margin added."""
    at = {"et": 2, "ru": 3}.get(lang, 1)

    def up(value: float, step: int) -> int:
        return int(value * EATING_OUT_MARGIN / step + 0.5) * step

    return [
        {"emoji": row[0], "name": row[at], "kcal": up(row[4], 10), "protein": row[5],
         "carbs": up(row[6], 1), "fat": up(row[7], 1)}
        for row in EATING_OUT
    ]


def default_data() -> Dict[str, Any]:
    return {
        "version": 1,
        "enabled": False,
        "protein_first": False,  # the simple view: calories only
        "show_protein": False,  # in the simple view, protein beside the calories
        "water_on": True,
        "targets": {"kcal": 0, "protein": 0, "carbs": 0, "fat": 0, "water": 2000},
        "foods": [],
        "recipes": [],
        "log": {},
        "skipped": [],  # days left untracked on purpose: neither empty nor missed
        "mood": {},  # day -> {"score": 1 (bad) to 5 (great), "tags": [...]}, how the day felt
        "diet_break": {},  # {"until": last day, "before": the diet's targets} while a break is on
        "diet_break_ended": "",  # the last day of the latest break
        "breaks": {},  # first day of a finished break -> {"to", "kcal", "carbs"}, to judge those days fairly
        "mood_hide_until": "",  # no calorie advice from the wellbeing ratings before this day
        "quick_per100": False,  # how quick add was last filled in
        "water": {},
        "weights": {},
        "pinned": [],
        "last_grams": {},
        "shopped": {},  # recipe id -> the to-do tasks its ingredients were added as
        "height_cm": 0,
        # for BMI and body fat; all optional, 0 / "" mean not given
        "body": {"sex": "", "birth_year": 0, "waist": 0, "neck": 0, "hip": 0, "lower_limits": False, "activity": ""},
        "goal": {"weight": 0, "pace": "steady"},
        "meals": [],  # saved meals, logged again in one tap
        "prepped": [],  # portions of a cooked batch waiting on their day to be eaten
        "reminders": {"dinner_on": False, "dinner_at": "19:00", "weigh_on": False, "weigh_at": "08:00", "weigh_day": "0",
                      "mood_on": True, "mood_at": "20:00"},
    }


def normalize(raw: Any) -> Dict[str, Any]:
    """A complete document from whatever was stored; parts of the wrong type fall back to empty."""
    data = default_data()
    if not isinstance(raw, dict):
        return data
    for key, empty in data.items():
        if key != "version" and isinstance(raw.get(key), type(empty)):
            data[key] = {**empty, **raw[key]} if key in ("targets", "body", "goal", "reminders") else raw[key]
    return data


BMI_LIMITS = (18.5, 25.0, 30.0)  # adults of either sex: below, from, from
# NICE NG246: risk starts lower for people of South Asian, Chinese, other Asian, Middle Eastern,
# Black African or African-Caribbean background
BMI_LIMITS_LOWER = (18.5, 23.0, 27.5)
ADULT_AGE = 18  # younger people are judged against growth charts, not these categories


def bmi(kg: float, height_cm: float) -> float:
    return kg / (height_cm / 100.0) ** 2


def bmi_category(value: float, limits: Tuple[float, float, float] = BMI_LIMITS) -> str:
    value = round(value, 1)
    return ("under", "normal", "over", "obese")[sum(value >= limit for limit in limits)]


def healthy_weights(height_cm: float, limits: Tuple[float, float, float] = BMI_LIMITS) -> Tuple[float, float]:
    """The weights giving a healthy BMI at this height."""
    square = (height_cm / 100.0) ** 2
    return limits[0] * square, (limits[1] - 0.1) * square


def waist_category(ratio: float) -> str:
    """Waist divided by height; the same limits for everyone (NICE NG246)."""
    ratio = round(ratio, 2)
    return "low" if ratio < 0.4 else "healthy" if ratio < 0.5 else "raised" if ratio < 0.6 else "high"


def tape_body_fat(sex: str, height: float, waist: float, neck: float, hip: float = 0) -> Optional[float]:
    """U.S. Navy (Hodgdon and Beckett) estimate from tape measurements in cm; None if some are missing."""
    if not (height and waist and neck) or sex not in ("male", "female") or (sex == "female" and not hip):
        return None
    around = waist - neck if sex == "male" else waist + hip - neck
    if around <= 0:
        return None
    if sex == "male":
        density = 1.0324 - 0.19077 * math.log10(around) + 0.15456 * math.log10(height)
    else:
        density = 1.29579 - 0.35004 * math.log10(around) + 0.22100 * math.log10(height)
    value = 495 / density - 450
    return value if 2 <= value <= 70 else None


def bmi_body_fat(value: float, age: int, sex: str) -> Optional[float]:
    """Deurenberg's adult estimate from BMI, age and sex; rougher than the tape one."""
    if age < ADULT_AGE or sex not in ("male", "female"):
        return None
    fat = 1.20 * value + 0.23 * age - 10.8 * (sex == "male") - 5.4
    return fat if 2 <= fat <= 70 else None


# --- calorie plan ---

ACTIVITY = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "very": 1.725, "extra": 1.9}
PACES = ("gentle", "steady", "fast", "extreme")
LOSS_RATES = dict(zip(PACES, (0.25, 0.5, 0.75, 1.0)))  # kg a week
GAIN_RATES = dict(zip(PACES, (0.15, 0.25, 0.4)))  # no extreme way up
KCAL_PER_KG = 7700
SAFETY = 0.95  # what people report about activity and food is rarely exact, so aim a little lower
FLOOR = {"female": 1200, "male": 1500}  # never suggest less


def resting_kcal(sex: str, kg: float, height_cm: float, age: int) -> float:
    """Mifflin-St Jeor."""
    return 10 * kg + 6.25 * height_cm - 5 * age + (5 if sex == "male" else -161)


def calorie_plan(sex: str, kg: float, height_cm: float, age: int, activity: str, goal_kg: float,
                 today: Optional[date] = None) -> Dict[str, Any]:
    """Suggested daily calories on the way to ``goal_kg``. ``status`` says why there is no suggestion:
    "missing" inputs, "young", or a "goal_low" for the height."""
    if sex not in FLOOR or not (kg and height_cm and age and activity in ACTIVITY and goal_kg):
        return {"status": "missing"}
    if age < ADULT_AGE:
        return {"status": "young"}
    lowest = healthy_weights(height_cm)[0]
    if goal_kg < lowest - 0.05 and goal_kg < kg + 0.5:
        return {"status": "goal_low", "lowest": lowest}
    today = today or date.today()
    maintain = resting_kcal(sex, kg, height_cm, age) * ACTIVITY[activity] * SAFETY
    away = goal_kg - kg
    direction = "keep" if abs(away) < 0.5 else "lose" if away < 0 else "gain"
    def option(pace: str, kcal: float, rate: float, floored: bool = False, blocked: str = "") -> Dict[str, Any]:
        weeks = abs(away) / rate if direction != "keep" and rate > 0.05 else None
        kcal = int(max(kcal, FLOOR[sex]) // 10 * 10)
        protein = round(1.6 * (min(kg, goal_kg) if direction == "lose" else kg))
        fat = round(0.3 * kcal / 9)
        return {
            "pace": pace, "kcal": kcal, "rate": max(0.0, rate), "floored": floored, "blocked": blocked,
            "protein": protein, "fat": fat, "carbs": max(0, round((kcal - 4 * protein - 9 * fat) / 4)),
            "date": today + timedelta(weeks=weeks) if weeks is not None and weeks < 260 and not blocked else None,
        }

    if direction == "keep":
        options = [option(PACES[0], maintain, 0.0)]
    elif direction == "gain":
        options = [option(pace, maintain + rate * KCAL_PER_KG / 7, rate) for pace, rate in GAIN_RATES.items()]
    else:
        options = []
        for pace, asked in LOSS_RATES.items():
            # Never more than 1% of body weight a week; the extreme pace is only for those it fits whole.
            rate = min(asked, kg * 0.01)
            wanted = maintain - rate * KCAL_PER_KG / 7
            blocked = "rate" if pace == "extreme" and asked > kg * 0.01 else "floor" if wanted < FLOOR[sex] else ""
            options.append(option(pace, wanted, rate, blocked=blocked))
        if all(o["blocked"] for o in options):  # no pace fits: offer the lowest safe amount instead
            options[0] = option(PACES[0], FLOOR[sex], (maintain - FLOOR[sex]) * 7 / KCAL_PER_KG, floored=True)
    return {"status": "ok", "direction": direction, "maintain": int(maintain // 10 * 10), "options": options}


def meal_for_hour(hour: int) -> str:
    if hour < 11:
        return "breakfast"
    if hour < 16:
        return "lunch"
    if 17 <= hour < 22:
        return "dinner"
    return "snack"


def _round(value: float) -> float:
    return round(float(value), 1)


def scaled(per100: Dict[str, Any], grams: float) -> Dict[str, float]:
    return {k: _round(float(per100.get(k, 0) or 0) * grams / 100.0) for k in MACROS}


def recipe_totals(recipe: Dict[str, Any]) -> Dict[str, float]:
    """Everything in the pot, from the raw ingredients."""
    out = dict.fromkeys(MACROS, 0.0)
    for part in recipe.get("ingredients", []):
        for key, value in scaled(part, float(part.get("grams", 0) or 0)).items():
            out[key] += value
    return {k: _round(v) for k, v in out.items()}


def recipe_per100(recipe: Dict[str, Any]) -> Dict[str, float]:
    """Per 100 g of the cooked dish: water lost or gained in cooking is in the cooked weight."""
    raw_weight = sum(float(p.get("grams", 0) or 0) for p in recipe.get("ingredients", []))
    cooked = float(recipe.get("cooked_g", 0) or 0) or raw_weight
    totals = recipe_totals(recipe)
    return {k: _round(v * 100.0 / cooked) if cooked > 0 else 0.0 for k, v in totals.items()}


# --- how the user feels ---

MOOD_TAGS = ("hungry", "tired", "sleep", "stress")
MOOD_LOW = 2.5  # a week averaging this or less counts as feeling low
MOOD_DAYS = 4  # rated days a week needs before it says anything
MOOD_STEP = 150  # calories added back in one suggestion
MOOD_HIDE_DAYS = 14
BREAK_WEEKS = (1, 2)  # lengths a diet break can have


class Nutrition:
    def __init__(self, base_dir: str):
        self.path = os.path.join(base_dir, FILE)
        self.day = date.today().isoformat()  # the day on screen, not saved
        self.period = 30  # days covered by the statistics on screen, not saved
        self.mood_span = "week"  # week, month or year in the wellbeing chart, not saved
        self.week = 0  # week in the calories chart: 0 is this one, -1 the one before; not saved
        self.data = default_data()
        self.reload()

    # --- file ---

    def reload(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8-sig") as f:
                self.data = normalize(json.load(f))
        except FileNotFoundError:
            self.data = default_data()
        except (OSError, ValueError):
            # keep the unreadable file for rescue instead of overwriting it with an empty one
            try:
                os.replace(self.path, f"{self.path}.damaged-{int(time.time())}")
            except OSError:
                pass
            self.data = default_data()

    def save(self) -> None:
        write_atomic(self.path, json.dumps(self.data, ensure_ascii=False, indent=2, allow_nan=False))

    @property
    def enabled(self) -> bool:
        return bool(self.data["enabled"])

    def set_enabled(self, on: bool) -> None:
        self.data["enabled"] = bool(on)
        self.save()

    def set_option(self, key: str, on: bool) -> None:
        """One of the on / off choices in Settings."""
        self.data[key] = bool(on)
        self.save()

    def shown_macros(self) -> Tuple[str, ...]:
        """What is tracked on screen besides calories."""
        if not self.data["protein_first"]:
            return ("protein", "carbs", "fat")
        return ("protein",) if self.data["show_protein"] else ()

    def set_settings(self, targets: Dict[str, float], protein_first: bool) -> None:
        self.data["targets"] = {**self.data["targets"], **{k: max(0, round(v)) for k, v in targets.items()}}
        self.data["protein_first"] = bool(protein_first)
        if self.data["diet_break"] and self.data["targets"]["kcal"] != self.data["diet_break"].get("kcal"):
            self._close_break(date.today())  # new targets were chosen: nothing to put back later
        self.save()

    def set_body(self, **values: Any) -> None:
        self.data["body"] = {**self.data["body"], **values}
        self.save()

    def age(self, today: Optional[date] = None) -> int:
        """Years, from the birth year; 0 when not given."""
        born = self.data["body"]["birth_year"]
        return (today or date.today()).year - born if born else 0

    def bmi_limits(self) -> Tuple[float, float, float]:
        return BMI_LIMITS_LOWER if self.data["body"]["lower_limits"] else BMI_LIMITS

    def set_height(self, cm: float) -> None:
        """0 clears it."""
        self.data["height_cm"] = max(0, round(cm))
        self.save()

    # --- foods ---

    def basic_foods(self, lang: str) -> List[Dict[str, Any]]:
        col = _LANG_COLUMN.get(lang, 1)
        return [
            {
                "key": f"b:{row[0]}", "name": row[col], "alt": row[1], "kcal": row[4], "protein": row[5],
                "carbs": row[6], "fat": row[7], "portions": [[f"food_unit_{row[8]}", row[9]]] if row[8] else [],
            }
            for row in BASIC_FOODS
        ]

    def own_foods(self) -> List[Dict[str, Any]]:
        return [{**f, "key": f"c:{f['id']}"} for f in self.data["foods"]]

    def recipe_foods(self) -> List[Dict[str, Any]]:
        out = []
        for recipe in self.data["recipes"]:
            out.append({"key": f"r:{recipe['id']}", "name": recipe["name"], **recipe_per100(recipe), "portions": []})
        return out

    def all_foods(self, lang: str) -> List[Dict[str, Any]]:
        return self.own_foods() + self.recipe_foods() + self.basic_foods(lang)

    def find(self, key: str, lang: str) -> Optional[Dict[str, Any]]:
        return next((f for f in self.all_foods(lang) if f["key"] == key), None)

    def search(self, query: str, lang: str, limit: int = 30) -> List[Dict[str, Any]]:
        """Pinned and recently used foods first; names that start with the query before the rest."""
        words = (query or "").casefold().split()
        recent = list(self.data["last_grams"])

        def rank(food: Dict[str, Any]) -> Tuple[int, int, int]:
            key = food["key"]
            starts = 0 if words and food["name"].casefold().startswith(words[0]) else 1
            used = -recent.index(key) if key in recent else 1
            return (starts, 0 if key in self.data["pinned"] else 1, used)

        found = [
            f for f in self.all_foods(lang)
            if all(w in f"{f['name']} {f.get('alt', '')}".casefold() for w in words)
        ]
        return sorted(found, key=rank)[:limit]

    def save_food(self, food: Dict[str, Any], food_id: Optional[int] = None) -> None:
        item = {
            "name": str(food["name"]).strip(),
            **{k: _round(food.get(k, 0) or 0) for k in MACROS},
            "portions": [[str(n).strip(), _round(g)] for n, g in food.get("portions", []) if str(n).strip() and g > 0],
        }
        if not item["name"]:
            raise ValueError("A food needs a name.")
        foods = self.data["foods"]
        if food_id is None:
            foods.append({"id": next_id(foods), **item})
        else:
            found = next((f for f in foods if f["id"] == food_id), None)
            if found is None:  # deleted on another device meanwhile
                foods.append({"id": food_id, **item})
            else:
                found.update(item)
        self.save()

    def save_recipe(self, name: str, ingredients: List[Dict[str, Any]], cooked_g: float, recipe_id: Optional[int] = None) -> None:
        if not name.strip() or not ingredients:
            raise ValueError("A recipe needs a name and ingredients.")
        item = {"name": name.strip(), "ingredients": [dict(p) for p in ingredients], "cooked_g": max(0.0, _round(cooked_g))}
        recipes = self.data["recipes"]
        if recipe_id is None:
            recipes.append({"id": next_id(recipes), **item})
        else:
            found = next((r for r in recipes if r["id"] == recipe_id), None)
            if found is None:
                recipes.append({"id": recipe_id, **item})
            else:
                found.update(item)
        self.save()

    def delete_food(self, key: str) -> None:
        """Logged meals keep their own numbers, so removing a food does not change history."""
        kind, _, ident = key.partition(":")
        bucket = {"c": "foods", "r": "recipes"}.get(kind)
        if not bucket:
            return
        self.data[bucket] = [i for i in self.data[bucket] if str(i["id"]) != ident]
        self.data["pinned"] = [k for k in self.data["pinned"] if k != key]
        self.data["last_grams"].pop(key, None)
        self.save()

    def toggle_pin(self, key: str) -> None:
        pinned = self.data["pinned"]
        self.data["pinned"] = [k for k in pinned if k != key] if key in pinned else pinned + [key]
        self.save()

    def pinned_foods(self, lang: str) -> List[Dict[str, Any]]:
        by_key = {f["key"]: f for f in self.all_foods(lang)}
        return [by_key[k] for k in self.data["pinned"] if k in by_key]

    def usual_grams(self, food: Dict[str, Any]) -> float:
        """The amount used last time, else one portion, else 100 g."""
        last = self.data["last_grams"].get(food["key"])
        if last:
            return float(last)
        return float(food["portions"][0][1]) if food.get("portions") else 100.0

    # --- log ---

    def entries(self, day: str) -> List[Dict[str, Any]]:
        return self.data["log"].get(day, [])

    def is_skipped(self, day: str) -> bool:
        return day in self.data["skipped"]

    def skip_day(self, day: str, on: bool = True) -> None:
        """Mark a day as not tracked (or take the mark off). Such a day is left out of every average,
        and gets no dinner reminder."""
        days = [d for d in self.data["skipped"] if d != day]
        self.data["skipped"] = sorted([*days, day]) if on else days
        self.save()

    def _append(self, day: str, entry: Dict[str, Any]) -> None:
        if day in self.data["skipped"]:  # food was logged after all
            self.data["skipped"] = [d for d in self.data["skipped"] if d != day]
        items = self.data["log"].setdefault(day, [])
        items.append({**entry, "id": next_id(items)})

    def log_food(self, day: str, meal: str, food: Dict[str, Any], grams: float) -> None:
        if grams <= 0:
            raise ValueError("The amount must be more than zero.")
        self._append(day, {"meal": meal, "name": food["name"], "key": food["key"], "grams": _round(grams), **scaled(food, grams)})
        last = self.data["last_grams"]
        last.pop(food["key"], None)
        self.data["last_grams"] = {**last, food["key"]: _round(grams)}  # newest last
        self.save()

    def quick_add(self, day: str, meal: str, name: str, kcal: float, protein: float = 0, carbs: float = 0, fat: float = 0,
                  grams: float = 0) -> None:
        """Totals typed in by hand; ``grams`` is the weight, if known, so the entry can be re-weighed."""
        if kcal <= 0:
            raise ValueError("Calories must be more than zero.")
        self._append(day, {
            "meal": meal, "name": name.strip(), "key": "", "grams": _round(grams),
            "kcal": _round(kcal), "protein": _round(protein), "carbs": _round(carbs), "fat": _round(fat),
        })
        self.save()

    def change_grams(self, day: str, entry_id: int, grams: float) -> None:
        for entry in self.entries(day):
            if entry["id"] == entry_id and entry.get("grams", 0) > 0 and grams > 0:
                factor = grams / entry["grams"]
                entry.update({k: _round(entry.get(k, 0) * factor) for k in MACROS}, grams=_round(grams))
        self.save()

    def delete_entry(self, day: str, entry_id: int) -> None:
        left = [e for e in self.entries(day) if e["id"] != entry_id]
        if left:
            self.data["log"][day] = left
        else:
            self.data["log"].pop(day, None)
        self.save()

    def previous_entries(self, day: str, meal: Optional[str] = None) -> List[Dict[str, Any]]:
        """What was logged the day before ``day``, in all meals or one."""
        before = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        return [e for e in self.entries(before) if meal is None or e["meal"] == meal]

    def copy_previous(self, day: str, meal: Optional[str] = None, ids: Optional[set] = None) -> int:
        """Copy the day before (all of it, one meal, or the entries in ``ids``) onto ``day``; returns how many."""
        items = [e for e in self.previous_entries(day, meal) if ids is None or e["id"] in ids]
        for entry in list(items):
            self._append(day, {k: v for k, v in entry.items() if k != "id"})
        if items:
            self.save()
        return len(items)

    def totals(self, day: str, meal: Optional[str] = None) -> Dict[str, float]:
        items = [e for e in self.entries(day) if meal is None or e["meal"] == meal]
        return {k: _round(sum(float(e.get(k, 0) or 0) for e in items)) for k in MACROS}

    def week_bank(self, day: str) -> Optional[float]:
        """Calories under (+) or over (-) the target in the six days before ``day``. Days with nothing
        logged do not count. None without a target or without any logged day."""
        end = date.fromisoformat(day)
        days = [(end - timedelta(days=i)).isoformat() for i in range(1, 7)]
        logged = [d for d in days if self.entries(d)]
        if not self.data["targets"]["kcal"] or not logged:
            return None
        return _round(sum(self.targets_on(d)["kcal"] - self.totals(d)["kcal"] for d in logged))

    # --- meal prep ---

    def plan_batch(self, dish: Dict[str, Any], cooked_g: float, portions: int, meal: str, first: str) -> None:
        """Split a cooked dish into equal portions, one a day from ``first``. Nothing counts as eaten
        until a portion is marked so."""
        if not 1 <= portions <= MAX_PORTIONS or cooked_g <= 0:
            raise ValueError("A batch needs a cooked weight and a sensible number of portions.")
        grams = _round(cooked_g / portions)
        items = self.data["prepped"]
        batch = next_id(items)
        for number in range(portions):
            items.append({
                "id": next_id(items), "batch": batch, "meal": meal, "name": dish["name"], "key": dish["key"],
                "day": (date.fromisoformat(first) + timedelta(days=number)).isoformat(),
                "grams": grams, **scaled(dish, grams),
            })
        self.save()

    def planned(self, day: str) -> List[Dict[str, Any]]:
        """The portions waiting on ``day``, in the order of the meals."""
        found = [p for p in self.data["prepped"] if p["day"] == day]
        return sorted(found, key=lambda p: MEALS.index(p["meal"]) if p["meal"] in MEALS else len(MEALS))

    def eat_planned(self, portion_id: int) -> None:
        """Log a planned portion on its day."""
        item = next((p for p in self.data["prepped"] if p["id"] == portion_id), None)
        if item is None:
            return
        self._append(item["day"], {k: v for k, v in item.items() if k not in ("id", "batch", "day")})
        self.data["prepped"] = [p for p in self.data["prepped"] if p["id"] != portion_id]
        self.save()

    def skip_planned(self, portion_id: int, today: Optional[date] = None) -> None:
        """Nothing was eaten that day: this portion and the later ones of its batch move on a day.
        A missed one comes to today, so skipping it does not leave it in the past."""
        item = next((p for p in self.data["prepped"] if p["id"] == portion_id), None)
        if item is None:
            return
        first = item["day"]  # kept: the loop changes the item itself too
        skipped = date.fromisoformat(first)
        shift = timedelta(days=max(1, ((today or date.today()) - skipped).days))
        for other in self.data["prepped"]:
            if other["batch"] == item["batch"] and other["day"] >= first:
                other["day"] = (date.fromisoformat(other["day"]) + shift).isoformat()
        self.save()

    def batches(self) -> List[Dict[str, Any]]:
        """What is left of each batch: portions, size and the days they are planned on."""
        found: Dict[int, List[Dict[str, Any]]] = {}
        for item in self.data["prepped"]:
            found.setdefault(item["batch"], []).append(item)
        out = [
            {"batch": batch, "name": items[0]["name"], "left": len(items), "grams": items[0]["grams"],
             "first": min(i["day"] for i in items), "last": max(i["day"] for i in items),
             "items": sorted(items, key=lambda i: i["day"])}
            for batch, items in found.items()
        ]
        return sorted(out, key=lambda b: (b["first"], b["name"]))

    def delete_batch(self, batch: int) -> None:
        self.data["prepped"] = [p for p in self.data["prepped"] if p["batch"] != batch]
        self.save()

    def last_planned_day(self) -> str:
        return max((p["day"] for p in self.data["prepped"]), default="")

    # --- goal ---

    def set_goal(self, **values: Any) -> None:
        self.data["goal"] = {**self.data["goal"], **values}
        self.save()

    def plan(self, today: Optional[date] = None) -> Dict[str, Any]:
        body = self.data["body"]
        return calorie_plan(body["sex"], self.latest_weight() or 0, self.data["height_cm"], self.age(today),
                            body["activity"], self.data["goal"]["weight"], today)

    # --- recent foods and saved meals ---

    def recent_foods(self, meal: str, lang: str, limit: int = 5, today: Optional[date] = None) -> List[Dict[str, Any]]:
        """What was eaten at this meal in the last 30 days, latest first, without the pinned foods."""
        today = today or date.today()
        by_key = {f["key"]: f for f in self.all_foods(lang)}
        found: List[str] = []
        for ago in range(30):
            for entry in reversed(self.entries((today - timedelta(days=ago)).isoformat())):
                key = entry.get("key")
                if entry["meal"] == meal and key in by_key and key not in found and key not in self.data["pinned"]:
                    found.append(key)
        return [by_key[k] for k in found[:limit]]

    def save_meal(self, name: str, day: str, meal: str) -> None:
        items = [{k: v for k, v in e.items() if k not in ("id", "meal")} for e in self.entries(day) if e["meal"] == meal]
        if not name.strip() or not items:
            raise ValueError("A saved meal needs a name and food.")
        meals = self.data["meals"]
        meals.append({"id": next_id(meals), "name": name.strip(), "meal": meal, "items": items})
        self.save()

    def log_meal(self, day: str, meal_id: int, meal: str = "") -> None:
        """``meal`` overrides the part of the day the saved meal came from."""
        saved = next(m for m in self.data["meals"] if m["id"] == meal_id)
        for item in saved["items"]:
            self._append(day, {**item, "meal": meal or saved["meal"]})
        self.save()

    def delete_meal(self, meal_id: int) -> None:
        self.data["meals"] = [m for m in self.data["meals"] if m["id"] != meal_id]
        self.save()

    # --- reminders ---

    def set_reminders(self, **values: Any) -> None:
        self.data["reminders"] = {**self.data["reminders"], **values}
        self.save()

    def reminder_times(self, now: datetime, days: int = 7) -> List[Tuple[datetime, str]]:
        """The coming food reminders as (when, "dinner", "weigh" or "mood"); none for what is already done."""
        settings, out = self.data["reminders"], []
        if not self.enabled:
            return out
        for ahead in range(days):
            day = now.date() + timedelta(days=ahead)
            iso = day.isoformat()
            for kind, done, due in (
                ("dinner", iso in self.data["skipped"] or any(e["meal"] == "dinner" for e in self.entries(iso)), True),
                ("weigh", iso in self.data["weights"], settings["weigh_day"] in ("daily", str(day.weekday()))),
                ("mood", iso in self.data["mood"], True),
            ):
                if not settings[f"{kind}_on"] or done or not due:
                    continue
                try:
                    at = day_time.fromisoformat(settings[f"{kind}_at"])
                except ValueError:
                    continue
                out.append((datetime.combine(day, at), kind))
        return sorted(out)

    # --- statistics ---

    def stats(self, days: int, today: Optional[date] = None) -> Dict[str, Any]:
        """Figures for the last ``days`` days. Only days with food logged count towards averages, and
        today is left out until it is over (unless it is the only day there is)."""
        today = today or date.today()
        window = [(today - timedelta(days=i)).isoformat() for i in range(days + 1)]
        done = [d for d in window[1:] if self.entries(d)] or [d for d in window[:1] if self.entries(d)]
        targets = self.data["targets"]
        totals = {d: self.totals(d) for d in done}

        def mean(values: List[float]) -> Optional[float]:
            return sum(values) / len(values) if values else None

        def shares(amounts: Dict[str, float]) -> Dict[str, float]:
            whole = sum(amounts.values())
            return {k: v / whole for k, v in amounts.items()} if whole else {}

        meals = dict.fromkeys(MEALS, 0.0)
        often: Dict[str, List[Any]] = {}
        for d in done:
            for entry in self.entries(d):
                meals[entry["meal"]] = meals.get(entry["meal"], 0.0) + float(entry.get("kcal", 0) or 0)
                if entry["name"]:
                    item = often.setdefault(entry.get("key") or entry["name"], [entry["name"], 0, 0.0])
                    item[1] += 1
                    item[2] += float(entry.get("kcal", 0) or 0)

        water = [self.water(d) for d in window[1:] if self.water(d)]
        weekend = [totals[d]["kcal"] for d in done if date.fromisoformat(d).weekday() >= 5]
        weekdays = [totals[d]["kcal"] for d in done if date.fromisoformat(d).weekday() < 5]
        return {
            "logged": len(done),
            "skipped": sum(self.is_skipped(d) and not self.entries(d) for d in window[1:]),
            "average": {k: mean([totals[d][k] for d in done]) for k in MACROS},
            "on_target": sum(abs(totals[d]["kcal"] - self.targets_on(d)["kcal"]) <= self.targets_on(d)["kcal"] * 0.1
                             for d in done) if targets["kcal"] else None,
            "protein_hits": sum(totals[d]["protein"] >= targets["protein"] for d in done) if targets["protein"] else None,
            "water": mean(water),
            "water_hits": sum(w >= targets["water"] for w in water) if targets["water"] else None,
            "meals": shares(meals),
            "split": shares({
                k: factor * sum(totals[d][k] for d in done) for k, factor in (("protein", 4), ("carbs", 4), ("fat", 9))
            }),
            "top": [tuple(v) for v in sorted(often.values(), key=lambda v: (-v[1], -v[2]))[:5]],
            "weekend": mean(weekend),
            "weekdays": mean(weekdays),
            "weight": self.weight_change(days, today),
        }

    # --- how the user feels ---

    def mood(self, day: str) -> Dict[str, Any]:
        return self.data["mood"].get(day) or {}

    def set_mood(self, day: str, score: int) -> None:
        """Rate the day; choosing the same rating again takes it away."""
        if not 1 <= score <= 5:
            raise ValueError("The rating is from 1 to 5.")
        old = self.mood(day)
        if old.get("score") == score:
            self.data["mood"].pop(day, None)
        else:
            self.data["mood"][day] = {**old, "score": score, "tags": old.get("tags", [])}
        self.save()

    def close_mood_question(self, day: str) -> None:
        """The answer is complete: the Today tab stops asking for that day."""
        if self.mood(day):
            self.data["mood"][day] = {**self.mood(day), "answered": True}
            self.save()

    def toggle_mood_tag(self, day: str, tag: str) -> None:
        old = self.mood(day)
        if not old or tag not in MOOD_TAGS:
            return
        tags = old.get("tags", [])
        self.data["mood"][day] = {**old, "tags": [x for x in tags if x != tag] if tag in tags else [*tags, tag]}
        self.save()

    def _moods(self, first: date, last: date) -> List[Tuple[str, Dict[str, Any]]]:
        return sorted((d, m) for d, m in self.data["mood"].items() if first.isoformat() <= d <= last.isoformat())

    def mood_series(self, span: str, today: Optional[date] = None) -> List[Tuple[date, date, Optional[float]]]:
        """(first day, last day, average rating) of each bar: the last 7 days one by one, the last
        five weeks, or the last twelve calendar months."""
        today = today or date.today()
        if span == "year":
            months = [divmod(today.year * 12 + today.month - 1 - back, 12) for back in range(11, -1, -1)]
            parts = [(date(y, m + 1, 1), date(y + (m == 11), (m + 1) % 12 + 1, 1) - timedelta(days=1)) for y, m in months]
        else:
            length, count = (7, 5) if span == "month" else (1, 7)
            ends = [today - timedelta(days=length * back) for back in range(count - 1, -1, -1)]
            parts = [(end - timedelta(days=length - 1), end) for end in ends]
        out = []
        for first, last in parts:
            scores = [m["score"] for _, m in self._moods(first, last)]
            out.append((first, last, sum(scores) / len(scores) if scores else None))
        return out

    def mood_calories(self, first: date, last: date) -> Tuple[Optional[float], Optional[float]]:
        """Average calories eaten on the days that felt bad (1-2) and on the days that felt good (4-5)."""
        low, good = [], []
        for day, mood in self._moods(first, last):
            if self.entries(day) and mood["score"] != 3:
                (low if mood["score"] < 3 else good).append(self.totals(day)["kcal"])
        return (sum(low) / len(low) if low else None, sum(good) / len(good) if good else None)

    def mood_advice(self, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
        """What to suggest after a week of feeling low while eating below maintenance: "raise" or "break"
        (with the new calorie target), "rest" (sleep or stress look like the cause) or "doctor"
        (low for three weeks). Never suggests eating less."""
        today = today or date.today()
        if today.isoformat() < self.data["mood_hide_until"]:
            return None
        plan, target = self.plan(today), self.data["targets"]["kcal"]
        if plan["status"] != "ok" or not target or target >= plan["maintain"] - 50:
            return None

        def week(back: int) -> List[Dict[str, Any]]:
            end = today - timedelta(days=7 * back)
            return [m for _, m in self._moods(end - timedelta(days=6), end)]

        def low(rated: List[Dict[str, Any]]) -> bool:
            return len(rated) >= MOOD_DAYS and sum(m["score"] for m in rated) / len(rated) <= MOOD_LOW

        if not low(week(0)):
            return None
        if low(week(1)) and low(week(2)):
            return {"kind": "doctor"}
        bad = [m for m in week(0) if m["score"] <= 2]
        rest = sum(bool({"sleep", "stress"} & set(m.get("tags", []))) for m in bad)
        body = sum(bool({"hungry", "tired"} & set(m.get("tags", []))) for m in bad)
        if rest > body:
            return {"kind": "rest"}
        recent = [(today - timedelta(days=i)).isoformat() for i in range(1, 57)]
        recent = [d for d in recent if d > self.data["diet_break_ended"]]  # dieting since the last break
        eaten = [self.totals(d)["kcal"] for d in recent if self.entries(d)]
        maintain = int(plan["maintain"] // 10 * 10)
        if len(eaten) >= 40 and sum(eaten) / len(eaten) < maintain - 50:
            return {"kind": "break", "kcal": maintain}
        return {"kind": "raise", "kcal": int(min(target + MOOD_STEP, maintain))}

    # --- diet break ---

    def break_kcal(self, today: Optional[date] = None) -> Optional[int]:
        """The calories a break would eat at, or None when there is no diet to take a break from."""
        plan, target = self.plan(today), self.data["targets"]["kcal"]
        if self.data["diet_break"] or plan["status"] != "ok" or plan["direction"] != "lose":
            return None
        maintain = int(plan["maintain"] // 10 * 10)
        return maintain if target and target < maintain - 50 else None

    def start_break(self, weeks: int, today: Optional[date] = None) -> None:
        """Eat at maintenance for ``weeks``; the added calories go to carbs. The diet targets are kept
        to be put back afterwards."""
        today = today or date.today()
        kcal = self.break_kcal(today)
        if kcal is None or weeks not in BREAK_WEEKS:
            raise ValueError("There is no diet to take a break from.")
        targets = self.data["targets"]
        before = {k: targets[k] for k in MACROS}
        if targets["carbs"]:
            targets["carbs"] = max(0, round(targets["carbs"] + (kcal - targets["kcal"]) / 4))
        targets["kcal"] = kcal
        self.data["diet_break"] = {"from": today.isoformat(), "until": (today + timedelta(weeks=weeks, days=-1)).isoformat(),
                                   "kcal": kcal, "carbs": targets["carbs"], "before": before}
        self.save()

    def targets_on(self, day: str) -> Dict[str, float]:
        """The targets that counted on ``day``: a break's calories on its days, the diet's otherwise."""
        targets, state = self.data["targets"], self.data["diet_break"]
        for first, past in self.data["breaks"].items():
            if first <= day <= past["to"]:
                return {**targets, "kcal": past["kcal"], "carbs": past["carbs"]}
        if state and not state.get("from", "") <= day <= state["until"]:
            return {**targets, **state["before"]}
        return targets

    def break_days_left(self, today: Optional[date] = None) -> int:
        """Days of the break still to go, today included; 0 without a break."""
        until = self.data["diet_break"].get("until")
        return max(0, (date.fromisoformat(until) - (today or date.today())).days + 1) if until else 0

    def _close_break(self, today: date) -> None:
        state = self.data["diet_break"]
        last = min(state["until"], (today - timedelta(days=1)).isoformat())
        if state.get("from") and state["from"] <= last:
            self.data["breaks"][state["from"]] = {"to": last, "kcal": state["kcal"], "carbs": state["carbs"]}
        self.data["diet_break"], self.data["diet_break_ended"] = {}, last

    def end_break(self, today: Optional[date] = None) -> None:
        """Back to the diet targets."""
        if self.data["diet_break"]:
            self.data["targets"] = {**self.data["targets"], **self.data["diet_break"]["before"]}
            self._close_break(today or date.today())
            self.save()

    def finish_break(self, today: Optional[date] = None) -> bool:
        """End a break whose time is up; True when it just did."""
        if not self.data["diet_break"] or self.break_days_left(today):
            return False
        self.end_break(today)
        return True

    def hide_mood_advice(self, today: Optional[date] = None) -> None:
        self.data["mood_hide_until"] = ((today or date.today()) + timedelta(days=MOOD_HIDE_DAYS)).isoformat()
        self.save()

    def use_mood_advice(self, kcal: int, today: Optional[date] = None) -> None:
        """Take the suggested target; the added calories go to carbs, protein and fat stay."""
        targets = self.data["targets"]
        if targets["carbs"]:
            targets["carbs"] = max(0, round(targets["carbs"] + (kcal - targets["kcal"]) / 4))
        targets["kcal"] = kcal
        self.hide_mood_advice(today)

    # --- water and weight ---

    def water(self, day: str) -> int:
        return int(self.data["water"].get(day, 0))

    def add_water(self, day: str, ml: int) -> None:
        total = max(0, self.water(day) + ml)
        if total:
            self.data["water"][day] = total
        else:
            self.data["water"].pop(day, None)
        self.save()

    def latest_weight(self) -> Optional[float]:
        weights = self.data["weights"]
        return float(weights[max(weights)]) if weights else None

    def set_weight(self, day: str, kg: float) -> None:
        """0 removes the day's weigh-in."""
        if kg > 0:
            self.data["weights"][day] = _round(kg)
        else:
            self.data["weights"].pop(day, None)
        self.save()

    def weigh_in_gap(self) -> Optional[float]:
        """Days that usually pass between weigh-ins (median of the last dozen)."""
        days = [date.fromisoformat(d) for d in sorted(self.data["weights"])[-13:]]
        gaps = [(b - a).days for a, b in zip(days, days[1:])]
        return float(statistics.median(gaps)) if gaps else None

    def weight_smoothing(self) -> str:
        """How the trend line suits the habit: "days" (7-day average) for frequent weighers, "count"
        (the last 3 weigh-ins) for about weekly ones, "" (the weigh-ins themselves) for rarer ones."""
        gap = self.weigh_in_gap()
        known = len(self.data["weights"]) >= 4  # fewer weigh-ins do not show a habit yet
        return "days" if not known or gap <= 3 else "count" if gap <= 10 else ""

    def weight_series(self, days: int = 60, today: Optional[date] = None) -> List[Tuple[str, float, float]]:
        """(date, weight, trend) oldest first, for the last ``days`` days. Someone who weighs rarely
        still gets their last six weigh-ins, so there is always a line to look at."""
        today = today or date.today()
        weights = self.data["weights"]
        every = sorted(d for d in weights if d <= today.isoformat())
        first = (today - timedelta(days=days - 1)).isoformat()
        shown = max(sum(d >= first for d in every), min(6, len(every)))
        smoothing = self.weight_smoothing()
        out = []
        for index in range(len(every) - shown, len(every)):
            day = every[index]
            if smoothing == "days":
                start = (date.fromisoformat(day) - timedelta(days=6)).isoformat()
                window = [weights[d] for d in every[:index + 1] if d >= start]
            elif smoothing == "count":
                window = [weights[d] for d in every[max(0, index - 2):index + 1]]
            else:
                window = [weights[day]]
            out.append((day, float(weights[day]), round(sum(window) / len(window), 2)))
        return out

    def weight_change(self, days: int, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
        """Change along the trend line, and the pace fitted through all the weigh-ins shown, so uneven
        gaps do not distort it. The pace is per week, or per month for people who weigh rarely."""
        series = self.weight_series(days, today)
        if len(series) < 2:
            return None
        at = [date.fromisoformat(d).toordinal() for d, _kg, _trend in series]
        result = {"change": series[-1][2] - series[0][2], "since": series[0][0], "pace": None, "unit": "week"}
        if at[-1] - at[0] >= 14:
            mean_day, mean_kg = sum(at) / len(at), sum(kg for _d, kg, _t in series) / len(series)
            slope = (sum((x - mean_day) * (kg - mean_kg) for x, (_d, kg, _t) in zip(at, series))
                     / sum((x - mean_day) ** 2 for x in at))
            result["unit"] = "week" if (self.weigh_in_gap() or 0) <= 10 else "month"
            result["pace"] = slope * (7 if result["unit"] == "week" else 30.4)
        return result
