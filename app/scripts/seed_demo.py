"""
seed_demo.py

Fills an **empty demo database** with a believable, busy community, for the
promo recordings (`demo/up.sh`, `G:\\Repos\\promo\\actpact\\`). Never run it
against a database somebody uses: it assumes it is alone.

Three passes:

1. **The cast and their history** -- ten members, ~17 challenges, months of
   check-ins -- written straight to the ORM by `generate_test_user.build`, the
   same engine the test fixture uses, so streaks, rings and the twelve-week
   grid are real derivations rather than numbers typed in.
2. **Everything social, through the app's own JSON API** (in-process, over
   `httpx.ASGITransport`, logged in as each member): groups, a subgroup, a
   join request, group challenges, two roadmaps, a pact with a referee,
   comments, replies and likes. Going through the routes is what makes the
   notifications, assignments and roadmap enrollments exactly what the app
   would have produced.
3. **Back-dating** what pass 2 created "now", so it reads as weeks of use.

    python -m app.scripts.seed_demo

The demo login is DEMO_EMAIL / DEMO_PASSWORD below (an operator account, so
the admin panel has someone to show it).
"""

import asyncio
import sys
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from httpx import ASGITransport, AsyncClient
from pydantic import TypeAdapter
from sqlalchemy import select, update

from app.database import AsyncSessionLocal
from app.models.challenge import (
    Challenge,
    ChallengeCategory,
    LifecycleStatus,
    Visibility,
)
from app.models.checkin import CheckIn
from app.models.comment import Comment
from app.models.enrollment import Enrollment
from app.models.notification import Notification
from app.models.reaction import Reaction
from app.models.roadmap import RoadmapEnrollment, RoadmapStepProgress
from app.models.stats import ChallengeStats
from app.models.user import User
from app.occurrences import local_today
from app.schemas.cadence import (
    CadenceUnion,
    OnceCadence,
    RecurringDaysCadence,
    RecurringQuotaCadence,
    ScheduleCadence,
)
from app.scripts import generate_test_user as engine

TZ = "Asia/Tehran"
DEMO_EMAIL = "sara.mohammadi@example.com"
DEMO_PASSWORD = "actpact-demo-1405"

ME = ("سارا محمدی", DEMO_EMAIL, "cameo-ivy")
PEERS = [
    ("علی رضایی", "ali.rezaei@example.com", "glyphs-cai"),  # 0
    ("نگار کریمی", "negar.karimi@example.com", "clay-calla"),  # 1
    ("امیرحسین جعفری", "amir.jafari@example.com", "bottts-neutral-cato"),  # 2
    ("مریم احمدی", "maryam.ahmadi@example.com", "marbles-iva"),  # 3
    ("رضا موسوی", "reza.mousavi@example.com", "critters-elio"),  # 4
    ("زهرا حسینی", "zahra.hosseini@example.com", "shapes-ilona"),  # 5
    ("محمد صادقی", "mohammad.sadeghi@example.com", "squircles-dov"),  # 6
    ("فاطمه نوری", "fatemeh.nouri@example.com", "slice-izumi"),  # 7
    ("حسین کاظمی", "hossein.kazemi@example.com", "stack-caleb"),  # 8
]
EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]
WORKDAYS = [0, 1, 2, 3, 4]  # Saturday .. Wednesday


def _me(policy: str, start: int, status: str = "active") -> dict:
    return {"policy": policy, "tz": TZ, "start": start, "status": status}


def demo_specs(now: datetime, today: date) -> list[dict]:
    """The challenges the community runs, in `generate_test_user`'s spec shape."""

    def at(days: int, hour: int, minute: int = 0) -> datetime:
        return datetime.combine(
            today + timedelta(days=days), time(hour, minute), tzinfo=ZoneInfo(TZ)
        ).astimezone(UTC)

    def spec(key, title, description, rules, category, cadence, *, owner, me,
             peers, created, due=None, goal=None,
             visibility=Visibility.PUBLIC.value,
             lifecycle=LifecycleStatus.ACTIVE.value):
        return {
            "key": key, "title": title, "description": description, "rules": rules,
            "category": category, "cadence": cadence, "visibility": visibility,
            "lifecycle": lifecycle, "due_days": due, "goal": goal, "owner": owner,
            "created_days_ago": created, "me": me, "peers": peers,
        }

    return [
        spec("steps", "۱۰ هزار قدم هر روز",
             "هر روز دست‌کم ده هزار قدم: پیاده‌روی صبح، پله به‌جای آسانسور یا یک "
             "دور کامل پارک. مسافتت را ثبت کن تا با هم به هدف جمعی برسیم.",
             "ثبت تا پایان همان روز. مسافت را به کیلومتر بنویس.",
             ChallengeCategory.FITNESS,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner="me", me=_me("today_open", 84), created=90, due=45,
             goal=(Decimal(400), "کیلومتر"),
             peers=[(0, "mostly", 80), (1, "spotty", 60), (2, "perfect", 40),
                    (3, "sparse", 30), (5, "mostly", 50), (6, "perfect", 22)]),
        spec("reading", "روزی ۲۰ صفحه کتاب",
             "هر روز بیست صفحه از هر کتابی که دوست داری. آخر ماه کتاب‌هایمان را "
             "به هم معرفی می‌کنیم.",
             "کتاب صوتی هم قبول است: هر ۲۰ دقیقه یک نوبت.",
             ChallengeCategory.MENTAL_HEALTH,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner=1, me=_me("mostly", 60), created=75,
             peers=[(3, "perfect", 55), (7, "mostly", 40), (8, "spotty", 30)]),
        spec("meditation", "مدیتیشن صبحگاهی",
             "ده دقیقه سکوت و تنفس آگاهانه، قبل از اینکه سراغ گوشی بروی.",
             "اول صبح، بدون موبایل.",
             ChallengeCategory.MENTAL_HEALTH,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner=3, me=_me("open_today_mixed", 40), created=50,
             peers=[(5, "mostly", 45), (7, "perfect", 30)]),
        spec("gym", "سه جلسه باشگاه در هفته",
             "هفته‌ای سه نوبت تمرین قدرتی یا هوازی، هر روزی که برنامه‌ات اجازه داد.",
             "هر جلسه دست‌کم ۴۵ دقیقه.",
             ChallengeCategory.FITNESS, RecurringQuotaCadence(period="week", count=3),
             owner="me", me=_me("quota_partial", 63), created=70, due=60,
             peers=[(0, "quota_full", 63), (4, "quota_thin", 50), (6, "quota_full", 40)]),
        spec("sugar", "یک ماه بدون قند و نوشابه",
             "سی روز بدون شیرینی، نوشابه و شکر اضافه. میوه آزاد است.",
             "قهوه و چای تلخ مجاز است.",
             ChallengeCategory.NUTRITION,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner=5, me=_me("mostly", 18), created=20, due=12,
             peers=[(1, "perfect", 18), (3, "spotty", 15), (7, "mostly", 18)]),
        spec("english", "کلاس زبان انگلیسی آنلاین",
             "جلسه‌های زنده مکالمه، طبق تقویم کلاس. هر جلسه یک موضوع تازه.",
             "ده دقیقه قبل از شروع وارد شو.",
             ChallengeCategory.PRODUCTIVITY,
             ScheduleCadence(datetimes=[at(-24, 18), at(-20, 18), at(-16, 18),
                                        at(-11, 18), at(-7, 18), at(-3, 18),
                                        at(0, 21), at(4, 18), at(9, 18)]),
             owner=2, me=_me("open_today_mixed", 26), created=30, due=20,
             peers=[(4, "perfect", 26), (8, "spotty", 20)]),
        spec("damavand", "صعود به دماوند",
             "سه برنامهٔ هم‌هوایی و بعد صعود به بام ایران. هنوز ثبت‌نام باز است.",
             "کفش و لباس کوهستان الزامی است.",
             ChallengeCategory.FITNESS,
             ScheduleCadence(datetimes=[at(6, 5), at(13, 5), at(21, 4)]),
             owner=4, me=_me("empty", 8), created=10, due=30,
             peers=[(0, "empty", 6), (8, "empty", 5)]),
        spec("tree", "کاشت یک نهال",
             "یک بار، یک نهال. محل کاشتش را بنویس تا نقشهٔ درخت‌هایمان پر شود.",
             "عکس نهال را نگه دار.",
             ChallengeCategory.SOCIAL_RESPONSIBILITY, OnceCadence(),
             owner=6, me=None, created=25,
             peers=[(0, "perfect", 20), (2, "perfect", 18), (5, "empty", 12),
                    (7, "perfect", 10)]),
        spec("firstaid", "دورهٔ کمک‌های اولیه",
             "ثبت‌نام و گذراندن دورهٔ کمک‌های اولیهٔ هلال‌احمر. یک کار، یک بار.",
             "گواهی دوره را نگه دار.",
             ChallengeCategory.SOCIAL_RESPONSIBILITY, OnceCadence(),
             owner=7, me=_me("empty", 14), created=16, due=25,
             peers=[(3, "perfect", 14), (6, "empty", 10)]),
        spec("swim", "۳۰ روز شنا",
             "یک ماه شنا، سه روز در هفته. تمام شد و همه به خط پایان رسیدیم.",
             "مهلت این چالش گذشته است.",
             ChallengeCategory.FITNESS,
             RecurringDaysCadence(
                 mode="weekdays", weekdays=[0, 2, 4],
                 end_date=datetime.combine(today - timedelta(days=6), time(20, 30), tzinfo=UTC)),
             owner=0, me=_me("perfect", 52, "completed"), created=60, due=-6,
             goal=(Decimal(60), "کیلومتر"),
             peers=[(1, "mostly", 52), (6, "spotty", 45)]),
        spec("walks", "دوازده پیاده‌روی در ماه",
             "ماهی دوازده پیاده‌روی بلند در طبیعت یا شهر.",
             "هر نوبت دست‌کم ۵ کیلومتر.",
             ChallengeCategory.FITNESS, RecurringQuotaCadence(period="month", count=12),
             owner=2, me=_me("quota_partial", 95), created=100, due=90,
             peers=[(4, "quota_full", 95), (5, "quota_missed", 70)]),
        spec("gratitude", "دفترچهٔ شکرگزاری",
             "هر شب سه چیزی که امروز بابتش ممنونم.",
             "فقط برای خودم.",
             ChallengeCategory.MENTAL_HEALTH,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner="me", me=_me("perfect", 21), created=21,
             visibility=Visibility.PRIVATE.value, peers=[]),
        spec("bike", "دوچرخه‌سواری جمعه‌ها",
             "هر جمعه صبح یک مسیر دوچرخه‌سواری گروهی. از پل طبیعت شروع می‌کنیم.",
             "کلاه ایمنی الزامی است.",
             ChallengeCategory.FITNESS, RecurringDaysCadence(mode="weekdays", weekdays=[6]),
             owner=8, me=None, created=55,
             peers=[(0, "perfect", 50), (4, "mostly", 50), (2, "spotty", 30)]),
        spec("python", "روزی یک تمرین پایتون",
             "هر روز یک مسئلهٔ کوچک برنامه‌نویسی. از مقدماتی شروع می‌کنیم و هر "
             "هفته کمی سخت‌تر می‌شود.",
             "لینک راه‌حلت را در یادداشت بگذار.",
             ChallengeCategory.PRODUCTIVITY,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner=2, me=None, created=40,
             peers=[(6, "mostly", 38), (8, "perfect", 30), (0, "spotty", 25),
                    (7, "mostly", 20)]),
        spec("sleep", "خواب قبل از نیمه‌شب",
             "هر شب قبل از ساعت دوازده در رختخواب، بدون گوشی.",
             "یک ساعت قبل از خواب صفحه‌نمایش خاموش.",
             ChallengeCategory.MENTAL_HEALTH,
             RecurringDaysCadence(mode="weekdays", weekdays=EVERY_DAY),
             owner=4, me=_me("spotty", 35), created=40,
             peers=[(3, "mostly", 35), (5, "perfect", 30)]),
        spec("run1000", "هزار کیلومتر دویدن جمعی",
             "هر کس هر قدر توانست بدود؛ با هم به هزار کیلومتر می‌رسیم.",
             "هفته‌ای دو نوبت، مسافت به کیلومتر.",
             ChallengeCategory.FITNESS, RecurringQuotaCadence(period="week", count=2),
             owner=0, me=None, created=80, goal=(Decimal(1000), "کیلومتر"),
             peers=[(2, "quota_full", 75), (4, "quota_full", 70), (6, "quota_thin", 60),
                    (8, "quota_full", 50)]),
        spec("beach", "پاک‌سازی ساحل نور",
             "چهار جمعهٔ پاییزی، جمع‌آوری زباله از ساحل. تمام شد؛ ممنون از همه.",
             "دستکش و کیسه همراه داشته باش.",
             ChallengeCategory.SOCIAL_RESPONSIBILITY,
             ScheduleCadence(datetimes=[at(-40, 8), at(-33, 8), at(-26, 8), at(-19, 8)]),
             owner=5, me=_me("perfect", 42), created=45, due=-15,
             lifecycle=LifecycleStatus.ARCHIVED.value,
             peers=[(1, "perfect", 42), (7, "mostly", 40)]),
    ]


GOAL_FILL = {"steps": 0.68, "swim": 1.0}


# ---------------------------------------------------------------------------
# pass 2: through the API
# ---------------------------------------------------------------------------


class Member:
    """One logged-in member talking to the app in-process."""

    def __init__(self, app, email: str):
        self.email = email
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="https://demo")

    async def login(self):
        await self.call("post", "/auth/login", {"email": self.email, "password": DEMO_PASSWORD})
        return self

    async def call(self, method: str, url: str, body=None, ok=(200, 201, 204)):
        r = await self.client.request(method, url, json=body)
        if r.status_code not in ok:
            raise RuntimeError(f"{self.email} {method.upper()} {url} -> {r.status_code}: {r.text}")
        return r.json() if r.content and r.headers.get("content-type", "").startswith("application/json") else None


def daily(weekdays=EVERY_DAY) -> dict:
    return {"kind": "recurring_days", "mode": "weekdays", "weekdays": weekdays}


async def social(app, ids: dict[str, int]) -> dict[str, int]:
    """Groups, roadmaps, a pact, comments and likes. Answers new challenge ids.

    Everything somebody is *put into* says `identity_mode: named`: the default
    (`member_choice`) resolves to anonymous for an assigned member, and a demo
    full of «عضو ناشناس» hides the people it exists to show."""
    me = await Member(app, DEMO_EMAIL).login()
    p = [await Member(app, e).login() for _, e, _ in PEERS]
    made: dict[str, int] = {}

    # -- my company, with a subgroup and two people waiting at the door
    company = await me.call("post", "/groups/", {
        "name": "استودیو نرم‌افزاری آوا", "kind": "company", "emblem": "bottts-neutral-dalia",
        "description": "تیم ۹ نفرهٔ ما؛ اینجا عادت‌های سالم محل کار را با هم می‌سازیم.",
    })
    for i in (0, 2, 3, 5, 6):
        await me.call("post", f"/groups/{company['id']}/members", {"identifier": PEERS[i][1]})
    team = await me.call("post", "/groups/", {
        "name": "تیم مهندسی", "kind": "team", "emblem": "bottts-neutral-eden",
        "parent_id": company["id"], "description": "توسعه‌دهنده‌های بک‌اند و موبایل.",
    })
    for i in (2, 6):
        await me.call("post", f"/groups/{team['id']}/members", {"identifier": PEERS[i][1]})
    link = await me.call("post", f"/groups/{company['id']}/invites/public")
    for i in (7, 8):
        await p[i].call("post", f"/invites/{link['code']}/request")
    move = await me.call("post", "/challenges/", {
        "title": "هر ساعت پنج دقیقه حرکت", "category": ChallengeCategory.FITNESS.value,
        "description": "پشت میز ماندن ممنوع: هر ساعت کاری پنج دقیقه کشش یا قدم‌زدن.",
        "rules": "روزهای کاری، شنبه تا چهارشنبه.",
        "identity_mode": "named", "cadence": daily(WORKDAYS), "group_id": company["id"],
        "group_audience": "all", "participation_mode": "mandatory",
    })
    lunch = await me.call("post", "/challenges/", {
        "title": "ناهار سالم از خانه", "category": ChallengeCategory.NUTRITION.value,
        "description": "هفته‌ای سه روز ناهار خانگی به‌جای فست‌فود.",
        "identity_mode": "named", "cadence": {"kind": "recurring_quota", "period": "week", "count": 3},
        "group_id": company["id"], "group_audience": "all",
    })
    made["move"], made["lunch"] = move["id"], lunch["id"]

    # -- a book club and a mountaineering team that added me
    club = await p[1].call("post", "/groups/", {
        "name": "باشگاه کتاب‌خوانی آبان", "kind": "other", "emblem": "marbles-ella",
        "description": "هر ماه یک کتاب، هر هفته یک گپ کوتاه دربارهٔ آن.",
    })
    for e in (DEMO_EMAIL, PEERS[3][1], PEERS[7][1], PEERS[8][1]):
        await p[1].call("post", f"/groups/{club['id']}/members", {"identifier": e})
    book = await p[1].call("post", "/challenges/", {
        "title": "کتاب ماه: سمفونی مردگان", "category": ChallengeCategory.MENTAL_HEALTH.value,
        "description": "چهار نشست کتاب‌خوانی در این ماه، هر نشست یک فصل.",
        "identity_mode": "named", "cadence": {"kind": "recurring_quota", "period": "month", "count": 4},
        "group_id": club["id"], "group_audience": "all",
    })
    made["book"] = book["id"]
    peak = await p[4].call("post", "/groups/", {
        "name": "گروه کوهنوردی قله", "kind": "team", "emblem": "critters-dalia",
        "description": "برنامه‌های آخر هفته و تمرین‌های آمادگی.",
    })
    for e in (DEMO_EMAIL, PEERS[0][1], PEERS[8][1]):
        await p[4].call("post", f"/groups/{peak['id']}/members", {"identifier": e})

    # -- a pact: me and Ali vouch for each other's guitar practice
    guitar = await me.call("post", "/challenges/", {
        "title": "روزی ۳۰ دقیقه تمرین گیتار", "category": ChallengeCategory.PRODUCTIVITY.value,
        "description": "پیمان دونفره: هر روز تمرین، و دوستم تأییدش می‌کند.",
        "identity_mode": "named", "cadence": daily(), "pact_with": PEERS[0][1], "visibility": "private",
    })
    await p[0].call("patch", f"/challenges/{guitar['id']}/referees/me", {"accept": True})
    made["guitar"] = guitar["id"]
    # -- Mohammad asks me to vouch for his quitting
    smoke = await p[6].call("post", "/challenges/", {
        "title": "ترک سیگار", "category": ChallengeCategory.MENTAL_HEALTH.value,
        "description": "هر روز بدون سیگار. دوستانم شاهد این قول‌اند.",
        "identity_mode": "named", "cadence": daily(), "review_mode": "referee", "visibility": "private",
    })
    await p[6].call("post", f"/challenges/{smoke['id']}/referees", {"identifier": DEMO_EMAIL})
    await p[6].call("post", f"/challenges/{smoke['id']}/referees", {"identifier": PEERS[3][1]})
    await p[3].call("patch", f"/challenges/{smoke['id']}/referees/me", {"accept": True})
    made["smoke"] = smoke["id"]

    # -- two roadmaps
    calm = await p[3].call("post", "/roadmaps/", {
        "title": "۲۱ روز تا ذهن آرام",
        "description": "سه قدم ساده: مدیتیشن صبح، کتاب‌خوانی، و خواب به‌موقع. "
                       "هر قدم که تمام شد قدم بعدی باز می‌شود.",
    })
    for cid, rule in ((ids["meditation"], {"kind": "count", "n": 10}),
                      (ids["reading"], {"kind": "streak", "n": 7}),
                      (ids["sleep"], {"kind": "duration", "days": 14})):
        await p[3].call("post", f"/roadmaps/{calm['id']}/steps",
                        {"challenge_id": cid, "completion_rule": rule})
    fit = await me.call("post", "/roadmaps/", {
        "title": "مسیر تناسب اندام مبتدی",
        "description": "از پیاده‌روی روزانه شروع کن، به باشگاه برس و تابستان دماوند را فتح کن.",
    })
    for cid, rule in ((ids["steps"], {"kind": "count", "n": 30}),
                      (ids["gym"], {"kind": "streak", "n": 4}),
                      (ids["damavand"], {"kind": "challenge_finished"})):
        await me.call("post", f"/roadmaps/{fit['id']}/steps",
                      {"challenge_id": cid, "completion_rule": rule})
    await me.call("post", f"/roadmaps/{calm['id']}/enroll")
    for i in (0, 6, 5):
        await p[i].call("post", f"/roadmaps/{fit['id']}/enroll")
    made["calm_roadmap"], made["fit_roadmap"] = calm["id"], fit["id"]

    # -- the conversation under the busiest challenges
    async def say(m: Member, cid: int, body: str, parent: int | None = None):
        return await m.call("post", f"/comments/challenge/{cid}",
                            {"body": body, "parent_id": parent})

    c1 = await say(p[0], ids["steps"], "امروز با پیاده‌روی تا محل کار ۱۲ هزار قدم شد 🔥")
    await say(me, ids["steps"], "عالیه علی! من هم از فردا ایستگاه آخر پیاده می‌شوم.", c1["id"])
    await say(p[2], ids["steps"], "دیروز جا ماندم ولی امروز جبران کردم 💪", c1["id"])
    c2 = await say(p[5], ids["steps"], "کسی اپ خوبی برای شمارش قدم سراغ دارد؟")
    await say(p[6], ids["steps"], "شمارندهٔ خود گوشی کافی است، فقط بگذار در جیبت بماند.", c2["id"])
    await say(p[3], ids["steps"], "هدف جمعی دارد پر می‌شود، ادامه بدهیم 👏")
    await say(p[1], ids["steps"], "پارک لاله عصرها برای پیاده‌روی بی‌نظیر است 🌳")
    c3 = await say(p[3], ids["reading"], "این هفته «کیمیاگر» را تمام کردم، پیشنهاد می‌کنم 📚")
    await say(me, ids["reading"], "من هم شروعش کردم، خیلی روان است.", c3["id"])
    await say(p[7], ids["reading"], "کتاب صوتی در مسیر مترو نجاتم داد 🎧")
    await say(p[2], ids["python"], "تمرین امروز سخت بود ولی حلش کردم 😅")
    await say(p[0], ids["tree"], "نهال کاج را در حیاط مدرسهٔ محله کاشتیم 🌱")
    await say(p[4], ids["damavand"], "برنامهٔ هم‌هوایی اول، توچال، ساعت ۵ صبح از دربند.")
    await say(me, ids["gym"], "این هفته دو جلسه رفتم، جمعه جلسهٔ سوم 🏋️")

    # -- likes, spread so every public card has a pulse
    likers = {
        "steps": (0, 1, 2, 3, 5, 6, 7, 8), "reading": (0, 3, 7, 8), "meditation": (5, 7, 1),
        "gym": (0, 4, 6), "sugar": (1, 3, 7, 8), "english": (4, 8), "damavand": (0, 8, 2, 6, 5),
        "tree": (0, 2, 5, 7, 3, 1), "python": (6, 8, 0, 7, 4), "bike": (0, 4, 2),
        "run1000": (2, 4, 6, 8, 1), "walks": (4, 5), "sleep": (3, 5), "firstaid": (3, 6),
    }
    for key, who in likers.items():
        for i in who:
            await p[i].call("put", f"/reactions/challenge/{ids[key]}/likes", {"liked": True})
    for key in ("reading", "tree", "damavand", "python"):
        await me.call("put", f"/reactions/challenge/{ids[key]}/likes", {"liked": True})

    for m in [me, *p]:
        await m.client.aclose()
    return made


# ---------------------------------------------------------------------------
# pass 3: give what the API wrote "now" a past
# ---------------------------------------------------------------------------


async def backfill(session, challenge_id: int, *, days: int, policies: dict[int, str],
                   referee_id: int | None, now: datetime):
    """Back-date one API-made challenge and write its members' histories."""
    challenge = await session.get(Challenge, challenge_id)
    challenge.created_at = now - timedelta(days=days)
    parsed = TypeAdapter(CadenceUnion).validate_python(challenge.cadence)
    enrollments = (await session.execute(
        select(Enrollment).where(Enrollment.challenge_id == challenge_id)
    )).scalars().all()
    stats = await session.get(ChallengeStats, challenge_id)
    for e in enrollments:
        e.start_date = local_today(e.timezone, now) - timedelta(days=days)
        e.created_at = now - timedelta(days=days)
        rows = engine.build_history(
            session, enrollment=e, challenge=challenge, cadence=parsed,
            policy=policies.get(e.user_id, "mostly"), now=now,
        )
        for r in rows:
            if referee_id and r.state == "completed":
                r.verdict = "approved"
                r.verdict_by_user_id = referee_id if referee_id != e.user_id else None
                r.verdict_at = r.occurred_at_utc + timedelta(hours=3)
            if r.state == "completed":
                stats.total_completions += 1
                stats.last_checkin_at = max(filter(None, [stats.last_checkin_at, r.occurred_at_utc]))
    await session.flush()


async def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError, OSError:
        pass
    from app.main import app

    now = datetime.now(UTC)
    async with AsyncSessionLocal() as session:
        if (await session.execute(select(User.id).limit(1))).first():
            sys.exit("seed_demo: the database is not empty. It only seeds a fresh demo database.")
        built = await engine.build(
            session, now, specs=demo_specs, me_account=ME, peers_accounts=PEERS,
            password=DEMO_PASSWORD, goal_fill=GOAL_FILL,
        )
        await session.execute(update(User).where(User.email == DEMO_EMAIL).values(
            role="admin", mobile="+989121234567", mobile_verified_at=now,
            created_at=now - timedelta(days=120)))
        await session.commit()
    ids = {spec["key"]: c.id for spec, c in built}

    made = await social(app, ids)

    async with AsyncSessionLocal() as session:
        users = {u.email: u.id for u in (await session.execute(select(User))).scalars()}
        me_id = users[DEMO_EMAIL]
        uid = [users[e] for _, e, _ in PEERS]
        await backfill(session, made["move"], days=30, now=now, referee_id=None,
                       policies={me_id: "today_open", uid[0]: "mostly", uid[2]: "perfect",
                                 uid[3]: "spotty", uid[5]: "mostly", uid[6]: "perfect"})
        await backfill(session, made["lunch"], days=35, now=now, referee_id=None,
                       policies={me_id: "quota_partial", uid[3]: "quota_full"})
        await backfill(session, made["book"], days=60, now=now, referee_id=None,
                       policies={me_id: "quota_partial", uid[1]: "quota_full", uid[3]: "quota_full"})
        await backfill(session, made["guitar"], days=24, now=now, referee_id=uid[0],
                       policies={me_id: "today_open", uid[0]: "today_open"})
        await backfill(session, made["smoke"], days=19, now=now, referee_id=uid[3],
                       policies={uid[6]: "today_open"})
        # Roadmap progress counts check-ins after a step opened: open it weeks ago.
        for rm_id, days in ((made["calm_roadmap"], 16), (made["fit_roadmap"], 40)):
            past = now - timedelta(days=days)
            await session.execute(update(RoadmapEnrollment).where(
                RoadmapEnrollment.roadmap_id == rm_id).values(created_at=past))
            await session.execute(update(RoadmapStepProgress).where(
                RoadmapStepProgress.unlocked_at.is_not(None),
                RoadmapStepProgress.roadmap_enrollment_id.in_(
                    select(RoadmapEnrollment.id).where(RoadmapEnrollment.roadmap_id == rm_id)),
            ).values(unlocked_at=past.replace(microsecond=0)))
        await session.commit()

        # Today's reports in the pact and the quitting act wait for a referee,
        # so both sides of the verification queue have something in it.
        today = local_today(TZ, now)
        for cid, user_id in ((made["guitar"], uid[0]), (made["smoke"], uid[6]),
                             (made["guitar"], me_id)):
            e = (await session.execute(select(Enrollment).where(
                Enrollment.challenge_id == cid, Enrollment.user_id == user_id))).scalar_one()
            session.add(CheckIn(
                enrollment_id=e.id, challenge_id=cid, occurrence_key=f"D{today.isoformat()}",
                state="completed", occurrence_local_date=today,
                occurred_at_utc=now - timedelta(hours=2), timezone=TZ, verdict="pending",
                note="امروز تمرین آکورد بار" if cid == made["guitar"] else "روز نوزدهم، هنوز محکم.",
                created_at=now - timedelta(hours=2)))
        await session.commit()

        # Spread the conversation and the feed over the past days, oldest first.
        for model in (Comment, Reaction, Notification):
            rows = (await session.execute(select(model).order_by(model.id))).scalars().all()
            for i, row in enumerate(rows):
                row.created_at = now - timedelta(minutes=37 * (len(rows) - i) + 5)
        notes = (await session.execute(select(Notification).where(
            Notification.user_id == me_id).order_by(Notification.id))).scalars().all()
        for n in notes[:-4]:  # the newest few stay unread, so the bell has a badge
            n.read_at = n.created_at + timedelta(minutes=20)
        await session.commit()

    # Open each roadmap once as its walkers: the page is what recomputes progress.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://demo") as c:
        for email in [DEMO_EMAIL] + [PEERS[i][1] for i in (0, 5, 6)]:
            c.cookies.clear()
            await c.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
            for rm in (made["calm_roadmap"], made["fit_roadmap"]):
                await c.get(f"/views/roadmaps/{rm}")

    print(f"demo ready: {len(PEERS) + 1} members, {len(ids) + 5} challenges.")
    print(f"log in as {DEMO_EMAIL} (password in app/scripts/seed_demo.py)")


if __name__ == "__main__":
    asyncio.run(main())
