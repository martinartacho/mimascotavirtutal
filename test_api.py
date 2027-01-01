import json
import os
import re
import secrets
import time
import unittest
from unittest.mock import patch

from starlette.websockets import WebSocketDisconnect
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import db
import pets
from app import create_app

os.environ["MASCOTAS2_REQUIRE_VERIFY"] = "0"
os.environ["MASCOTAS2_RESIDENTS"] = "0"
os.environ["MASCOTAS2_REMINDERS"] = "0"
os.environ["MASCOTAS2_RATELIMIT"] = "0"
TEST_URL = "mysql+pymysql://root@127.0.0.1:3306/mascotas2_testing"
PW = secrets.token_urlsafe(16)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = db.make_engine(TEST_URL)

    def setUp(self):
        with self.engine.begin() as c:
            for table in ("usage_day", "activity_log", "events", "acts", "pantry", "outbreaks", "messages", "invitations", "meetings", "notifications", "push_subs", "pets", "users", "kv"):
                c.execute(text(f"DELETE FROM {table}"))
            c.execute(text("INSERT INTO outbreaks (kind, starts_at) VALUES ('virus', '2099-01-01 00:00:00')"))
        noon = datetime.now(pets.GAME_TZ).replace(hour=12, minute=0, second=0, microsecond=0)
        with self.engine.begin() as c:
            c.execute(text("REPLACE INTO kv (`key`, value) VALUES ('clock_offset_h', :v)"), {"v": str((noon - datetime.now(timezone.utc)).total_seconds() / 3600)})
        pets.CFG.update({k: v[1] for k, v in pets.SETTINGS.items()})
        pets.CFG.update({"pay_weekly": 10, "reward_move": 0, "penalty_move": 0, "action_pause_seconds": 0})
        self.client = TestClient(create_app(self.engine, secret="x" * 32))
        r = self.client.post("/api/register", json={"email": "ana@example.com", "password": PW, "alias": "ana"})
        self.assertEqual(r.status_code, 201)

    def adopt(self, species="cat", name="Misi", age="adulto", sex="f", licensed=True) -> dict:
        if licensed:
            with self.engine.begin() as c:
                c.execute(text("UPDATE pets SET licensed_at = :n WHERE licensed_at IS NULL"), {"n": self.gnow()})
        r = self.client.post("/api/pets", json={"name": name, "species": species, "age": age, "sex": sex})
        self.assertEqual(r.status_code, 201)
        if r.json()["welcome_pay"]:
            with self.engine.begin() as c:
                c.execute(text("UPDATE users SET ratos = ratos - :w, last_pay_at = last_pay_at"), {"w": r.json()["welcome_pay"]})
        self.stock_up()
        return r.json()["pets"][-1]

    def gnow(self) -> datetime:
        with self.engine.connect() as c:
            off = float(c.execute(text("SELECT value FROM kv WHERE `key`='clock_offset_h'")).scalar() or 0)
        return (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=off)).replace(microsecond=0)

    def license_all(self):
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET licensed_at = :n WHERE licensed_at IS NULL"), {"n": self.gnow()})

    def stock_up(self, qty=99):
        with self.engine.begin() as c:
            uid = c.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
            for item in ("water", "food:cat", "food:dog", "food:rabbit", "clean:cat", "clean:dog", "clean:rabbit"):
                c.execute(text("REPLACE INTO pantry (user_id, item, qty) VALUES (:u, :i, :q)"), {"u": uid, "i": item, "q": qty})

    def advance(self, hours: float) -> None:
        with self.engine.begin() as c:
            row = c.execute(text("SELECT value FROM kv WHERE `key`='clock_offset_h'")).scalar()
            new = float(row or 0) + hours
            c.execute(text("REPLACE INTO kv (`key`, value) VALUES ('clock_offset_h', :v)"), {"v": str(new)})

    def pet(self, pid: int) -> dict:
        return next(p for p in self.client.get("/api/state").json()["pets"] if p["id"] == pid)

    def act(self, pid: int, need: str):
        return self.client.post(f"/api/pets/{pid}/act/{need}")


class SeoTest(Base):
    def test_robots_blocks_only_the_api_and_points_to_the_sitemap(self):
        r = self.client.get("/robots.txt")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Disallow: /api/", r.text)
        self.assertIn("/sitemap.xml", r.text)
        self.assertNotIn("Disallow: /\n", r.text)

    def test_sitemap_lists_home_rules_and_privacy_in_three_languages(self):
        r = self.client.get("/sitemap.xml")
        self.assertEqual(r.status_code, 200)
        self.assertIn("xml", r.headers["content-type"])
        for path in ("/normas?lang=ca", "/privacidad?lang=es", "/privacitat?lang=ca", "/privacy?lang=en"):
            self.assertIn(path, r.text)
        self.assertEqual(r.text.count("<url>"), 7)
        self.assertNotIn("/api/", r.text)

    def test_public_pages_have_canonical_hreflang_and_description(self):
        for path, lang in (("/normas?lang=ca", "ca"), ("/privacy?lang=en", "en")):
            html = self.client.get(path).text
            self.assertIn('rel="canonical"', html)
            self.assertIn('hreflang="x-default"', html)
            self.assertIn('name="description"', html)
            self.assertIn(f'<html lang="{lang}">', html)

    def test_home_has_title_canonical_share_image_and_structured_data(self):
        html = self.client.get("/").text
        self.assertIn("juego gratis", html)
        self.assertIn('rel="canonical"', html)
        self.assertIn("/static/og.png", html)
        self.assertIn("application/ld+json", html)
        self.assertNotIn("__BASE__", html)
        self.assertEqual(self.client.get("/static/og.png").status_code, 200)


class RetentionTest(Base):
    def make_me_admin(self):
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_admin = 1 WHERE email = 'ana@example.com'"))

    def add_usage(self, alias, days_after_signup):
        with self.engine.begin() as c:
            uid, born = c.execute(text("SELECT id, created_at FROM users WHERE alias = :a"), {"a": alias}).one()
            for n in days_after_signup:
                day = (born + timedelta(days=n)).date()
                c.execute(text("INSERT INTO usage_day (user_id, day, visible_s, sessions, first_at, last_at, longest_s, cur_visible_s, warned) VALUES (:u, :d, 60, 1, :t, :t, 60, 0, 0)"), {"u": uid, "d": day, "t": born + timedelta(days=n)})

    def test_only_admins_see_it(self):
        self.assertEqual(self.client.get("/api/admin/retention").status_code, 403)

    def test_return_rates_count_only_days_that_have_arrived(self):
        bea = TestClient(self.client.app)
        self.assertEqual(bea.post("/api/register", json={"email": "bea@example.com", "password": PW, "alias": "bea"}).status_code, 201)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET created_at = :t WHERE alias = 'bea'"), {"t": self.gnow() - timedelta(days=10)})
        self.add_usage("bea", [1, 7])
        self.make_me_admin()
        d = self.client.get("/api/admin/retention").json()
        self.assertEqual(len(d["accounts"]), 1)
        row = d["accounts"][0]
        self.assertEqual(row["users"], 1)
        self.assertEqual(row["back"]["1"], {"back": 1, "of": 1})
        self.assertEqual(row["back"]["3"], {"back": 0, "of": 1})
        self.assertEqual(row["back"]["7"], {"back": 1, "of": 1})
        self.assertEqual(row["back"]["14"], {"back": 0, "of": 0})
        self.assertEqual((row["adopted"], row["cared"]), (0, 0))
        self.assertEqual(d["guests"], [])

    def test_admins_are_left_out_and_adoption_is_counted(self):
        self.make_me_admin()
        self.assertEqual(self.client.get("/api/admin/retention").json()["accounts"], [])
        bea = TestClient(self.client.app)
        bea.post("/api/register", json={"email": "bea@example.com", "password": PW, "alias": "bea"})
        bea.post("/api/pets", json={"name": "Luna", "species": "cat", "age": "adulto", "sex": "f"})
        row = self.client.get("/api/admin/retention").json()["accounts"][0]
        self.assertEqual((row["users"], row["adopted"]), (1, 1))

    def test_guests_are_apart_and_conversions_are_remembered(self):
        g = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24)))
        g2 = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24)))
        self.assertEqual(g.post("/api/guest", json={"species": "cat"}).status_code, 201)
        self.assertEqual(g2.post("/api/guest", json={"species": "dog"}).status_code, 201)
        self.assertEqual(g.post("/api/guest/upgrade", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"}).status_code, 200)
        self.make_me_admin()
        d = self.client.get("/api/admin/retention").json()
        self.assertEqual((d["guests_total"], d["guests_converted"]), (2, 1))
        self.assertEqual(d["accounts"], [])
        self.assertEqual(d["guests"][0]["users"], 2)


class ClientIpTest(unittest.TestCase):
    def ip(self, peer, header=None):
        from types import SimpleNamespace
        import ratelimit
        headers = {"cf-connecting-ip": header} if header else {}
        return ratelimit.client_ip(SimpleNamespace(client=SimpleNamespace(host=peer), headers=headers))

    def test_behind_cloudflare_the_real_visitor_ip_is_used(self):
        self.assertEqual(self.ip("104.22.139.6", "83.45.1.9"), "83.45.1.9")
        self.assertEqual(self.ip("2606:4700::1", "83.45.1.9"), "83.45.1.9")

    def test_a_forged_header_from_outside_cloudflare_is_ignored(self):
        self.assertEqual(self.ip("203.0.113.7", "1.2.3.4"), "203.0.113.7")

    def test_a_bad_header_from_cloudflare_falls_back_to_the_peer(self):
        self.assertEqual(self.ip("104.22.139.6", "no-es-ip"), "104.22.139.6")
        self.assertEqual(self.ip("104.22.139.6"), "104.22.139.6")

    def test_two_visitors_behind_the_same_edge_do_not_block_each_other(self):
        import ratelimit
        ratelimit.clear()
        os.environ["MASCOTAS2_RATELIMIT"] = "1"
        self.addCleanup(lambda: os.environ.__setitem__("MASCOTAS2_RATELIMIT", "0"))
        self.addCleanup(ratelimit.clear)
        for _ in range(5):
            ratelimit.hit(f"reg:{self.ip('104.22.139.6', '83.45.1.9')}", 3600)
        with self.assertRaises(Exception):
            ratelimit.check(f"reg:{self.ip('104.22.139.6', '83.45.1.9')}", 5, 3600)
        ratelimit.check(f"reg:{self.ip('104.22.139.6', '90.1.2.3')}", 5, 3600)


class RateLimitTest(Base):
    def setUp(self):
        super().setUp()
        import ratelimit
        ratelimit.clear()
        os.environ["MASCOTAS2_RATELIMIT"] = "1"
        self.addCleanup(lambda: os.environ.__setitem__("MASCOTAS2_RATELIMIT", "0"))
        self.addCleanup(ratelimit.clear)

    def test_login_blocks_after_failures_and_success_resets(self):
        other = TestClient(create_app(self.engine, secret="y" * 32))
        bad = {"email": "ana@example.com", "password": secrets.token_urlsafe(12)}
        for _ in range(7):
            self.assertEqual(other.post("/api/login", json=bad).status_code, 401)
        self.assertEqual(other.post("/api/login", json={"email": "ana@example.com", "password": PW}).status_code, 200)
        for _ in range(8):
            self.assertEqual(other.post("/api/login", json=bad).status_code, 401)
        self.assertEqual(other.post("/api/login", json=bad).status_code, 429)
        self.assertEqual(other.post("/api/login", json={"email": "ana@example.com", "password": PW}).status_code, 429)
        self.assertEqual(other.post("/api/login", json={"email": "otra@example.com", "password": PW}).status_code, 401)

    def test_register_blocks_sixth_per_ip(self):
        other = TestClient(create_app(self.engine, secret="y" * 32))
        codes = [other.post("/api/register", json={"email": f"n{i}@example.com", "password": PW, "alias": f"nom{i}"}).status_code for i in range(6)]
        self.assertEqual(codes, [201, 201, 201, 201, 201, 429])


class AccountTest(Base):
    def test_login_and_protection(self):
        other = TestClient(create_app(self.engine, secret="y" * 32))
        self.assertEqual(other.get("/api/state").status_code, 401)
        self.assertEqual(other.post("/api/login", json={"email": "ana@example.com", "password": secrets.token_urlsafe(12)}).status_code, 401)
        self.assertEqual(other.post("/api/login", json={"email": "ana@example.com", "password": PW}).status_code, 200)
        self.assertEqual(other.post("/api/register", json={"email": "ana@example.com", "password": PW, "alias": "ana2"}).status_code, 409)

    def test_login_returns_account_language(self):
        self.client.get("/api/state", headers={"x-lang": "ca"})
        other = TestClient(create_app(self.engine, secret="w" * 32))
        r = other.post("/api/login", json={"email": "ana@example.com", "password": PW}, headers={"x-lang": "en"})
        self.assertEqual(r.json()["lang"], "ca")

    def test_adopt_limits_and_privacy(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.client.post("/api/pets", json={"name": "", "species": "cat"}).status_code, 422)
        self.assertEqual(self.client.post("/api/pets", json={"name": "X", "species": "dragon"}).status_code, 422)
        self.adopt(name="B")
        self.adopt(name="C")
        self.assertEqual(self.client.post("/api/pets", json={"name": "D", "species": "cat"}).status_code, 409)
        other = TestClient(create_app(self.engine, secret="z" * 32))
        other.post("/api/register", json={"email": "b@example.com", "password": PW, "alias": "bea"})
        self.assertEqual(other.post(f"/api/pets/{pid}/act/food").status_code, 404)

    def test_a_young_pet_blocks_new_adoptions_until_it_is_adult(self):
        cub = self.adopt(age="cria", name="Mini")
        state = self.client.get("/api/state").json()
        self.assertFalse(state["adoption"]["allowed"])
        self.assertIn("Mini", state["adoption"]["reason"])
        self.assertEqual((cub["stage"], cub["adult_in_days"], cub["sex_name"]), ("cria", 7, "hembra"))
        self.assertEqual(self.client.post("/api/pets", json={"name": "Otra", "species": "dog", "age": "adulto"}).status_code, 409)
        self.advance(24 * 7 + 1)
        for need in ("food", "water", "clean", "move"):
            self.act(cub["id"], need)
        self.license_all()
        self.assertTrue(self.client.get("/api/state").json()["adoption"]["allowed"])
        self.assertEqual(self.client.post("/api/pets", json={"name": "Otra", "species": "dog", "age": "joven", "sex": "m"}).status_code, 201)

    def test_adoption_catalog_and_rules_page(self):
        cat = self.client.get("/api/adoption").json()
        self.assertEqual([s["key"] for s in cat["species"]], ["cat", "dog", "rabbit"])
        self.assertEqual({a["key"]: a["adult_in"] for a in cat["ages"]}, {"cria": 7, "joven": 4, "adulto": 0})
        page = self.client.get("/normas")
        self.assertEqual(page.status_code, 200)
        self.assertIn("5 ratos + 3 por cada día entero", page.text)
        self.assertEqual(self.client.post("/api/pets", json={"name": "X", "species": "cat", "sex": "z"}).status_code, 422)


class ExcessTest(Base):
    def test_ladder_full_then_ill_then_clinic(self):
        pid = self.adopt()["id"]
        self.assertFalse(self.act(pid, "food").json()["excess"])
        first = self.act(pid, "food").json()
        self.assertEqual((first["excess"], first["stage"]), (True, 1))
        self.assertEqual(self.pet(pid)["state"], "ok")
        second = self.act(pid, "food").json()
        self.assertEqual(second["stage"], 2)
        self.assertEqual((self.pet(pid)["state"], self.pet(pid)["illness"]), ("ill", "indigestion"))
        third = self.act(pid, "food").json()
        self.assertEqual(third["stage"], 3)
        self.assertEqual(self.pet(pid)["state"], "clinic")
        self.assertEqual(self.act(pid, "food").status_code, 409)

    def test_each_need_has_its_own_illness_and_dots_turn_red(self):
        for need, kind in (("water", "bloating"), ("clean", "irritation"), ("move", "strain")):
            pid = self.adopt(name=f"P{need}")["id"]
            self.act(pid, need)
            self.act(pid, need)
            self.assertEqual(self.pet(pid)["needs"][need]["colour"], "over")
            self.act(pid, need)
            self.assertEqual(self.pet(pid)["illness"], kind, need)

    def test_dogs_need_two_cleanings_before_it_is_an_excess(self):
        pid = self.adopt("dog", "Rex")["id"]
        self.assertFalse(self.act(pid, "clean").json()["excess"])
        self.assertFalse(self.act(pid, "clean").json()["excess"])
        self.assertTrue(self.act(pid, "clean").json()["excess"])

    def test_excess_older_than_a_day_is_forgotten(self):
        pid = self.adopt()["id"]
        self.act(pid, "food")
        self.act(pid, "food")
        self.advance(25)
        self.act(pid, "food")
        self.assertEqual(self.act(pid, "food").json()["stage"], 1)

    def test_treatment_costs_ratos_and_cures(self):
        pid = self.adopt()["id"]
        for _ in range(3):
            self.act(pid, "water")
        self.assertEqual(self.pet(pid)["state"], "ill")
        r = self.client.post(f"/api/pets/{pid}/treat")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["ratos"], 27)
        self.assertEqual(self.pet(pid)["state"], "ok")
        self.assertEqual(self.client.post(f"/api/pets/{pid}/treat").status_code, 409)


class ClinicTest(Base):
    def overdo(self, pid):
        for _ in range(4):
            self.act(pid, "food")

    def test_clinic_exit_costs_more_each_day(self):
        pid = self.adopt()["id"]
        self.overdo(pid)
        self.assertEqual(self.pet(pid)["state"], "clinic")
        self.assertEqual(self.pet(pid)["clinic_cost"], 5)
        self.advance(49)
        self.assertEqual(self.pet(pid)["clinic_cost"], 11)
        r = self.client.post(f"/api/pets/{pid}/discharge")
        self.assertEqual((r.status_code, r.json()["ratos"]), (200, 19))
        self.assertEqual(self.pet(pid)["state"], "ok")
        self.assertEqual(self.client.post(f"/api/pets/{pid}/discharge").status_code, 409)

    def test_not_enough_ratos_to_leave_the_clinic(self):
        pid = self.adopt()["id"]
        self.overdo(pid)
        self.advance(24 * 6)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = -10"))
        self.assertEqual(self.client.post(f"/api/pets/{pid}/discharge").status_code, 409)

    def test_seven_days_in_the_clinic_send_it_to_the_shelter_and_it_can_be_reclaimed(self):
        pid = self.adopt()["id"]
        self.overdo(pid)
        self.advance(24 * 7 + 1)
        self.assertEqual(self.pet(pid)["state"], "shelter")
        self.assertEqual(self.pet(pid)["shelter_cost"], 15)
        r = self.client.post(f"/api/pets/{pid}/reclaim")
        self.assertEqual((r.status_code, r.json()["ratos"]), (200, 15))
        self.assertEqual(self.pet(pid)["state"], "ok")

    def test_fourteen_days_in_the_shelter_lose_the_pet(self):
        pid = self.adopt()["id"]
        self.overdo(pid)
        self.advance(24 * 7 + 24 * 14 + 2)
        self.assertEqual(self.pet(pid)["state"], "lost")
        self.assertEqual(self.client.post(f"/api/pets/{pid}/reclaim").status_code, 409)


class DiaryTest(Base):
    def entries(self, pid):
        return self.client.get(f"/api/pets/{pid}/diary").json()["entries"]

    def test_the_diary_tells_the_whole_story(self):
        pid = self.adopt(name="Lola")["id"]
        self.act(pid, "food")
        for _ in range(3):
            self.act(pid, "water")
        self.client.post(f"/api/pets/{pid}/treat")
        kinds = [e["kind"] for e in self.entries(pid)]
        self.assertEqual(kinds[-1], "adopted")
        for k in ("care", "excess", "ill", "treat"):
            self.assertIn(k, kinds)
        self.assertEqual(kinds[0], "treat")

    def test_neglect_is_written_with_its_own_dates(self):
        pid = self.adopt()["id"]
        self.advance(24 * 11 + 1)
        self.assertEqual(self.pet(pid)["state"], "shelter")
        texts = [e["text"] for e in self.entries(pid)]
        self.assertTrue(any("Enfermó por descuido" in t for t in texts))
        self.assertTrue(any("clínica" in t for t in texts))
        self.assertTrue(any("protectora" in t for t in texts))

    def test_only_the_owner_reads_the_diary(self):
        pid = self.adopt()["id"]
        other = TestClient(create_app(self.engine, secret="q" * 32))
        other.post("/api/register", json={"email": "c@example.com", "password": PW, "alias": "cleo"})
        self.assertEqual(other.get(f"/api/pets/{pid}/diary").status_code, 404)

    def test_rabbits_eat_twice_a_day(self):
        pid = self.adopt("rabbit", "Nube")["id"]
        self.assertFalse(self.act(pid, "food").json()["excess"])
        self.assertFalse(self.act(pid, "food").json()["excess"])
        self.assertTrue(self.act(pid, "food").json()["excess"])


class PayTest(Base):
    def state(self):
        return self.client.get("/api/state").json()

    def test_the_weekly_pay_is_claimed_once_every_seven_days(self):
        self.assertFalse(self.state()["pay"]["ready"])
        self.assertEqual(self.client.post("/api/pay").status_code, 409)
        self.advance(24 * 7 + 1)
        self.assertTrue(self.state()["pay"]["ready"])
        r = self.client.post("/api/pay")
        self.assertEqual((r.status_code, r.json()["got"], r.json()["ratos"]), (200, 10, 40))
        self.assertFalse(r.json()["pay"]["ready"])
        self.assertEqual(self.client.post("/api/pay").status_code, 409)

    def test_the_pay_saves_a_pet_in_the_clinic(self):
        pid = self.adopt()["id"]
        for _ in range(4):
            self.act(pid, "food")
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = -15, last_pay_at = last_pay_at - INTERVAL 5 DAY"))
        self.advance(49)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/discharge").status_code, 409)
        self.assertEqual(self.client.post("/api/pay").status_code, 200)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/discharge").status_code, 200)


class WelcomePayTest(Base):
    def test_the_first_adoption_pays_at_once_and_restarts_the_week(self):
        before = self.client.get("/api/state").json()["ratos"]
        r = self.client.post("/api/pets", json={"name": "Uno", "species": "cat", "sex": "f", "age": "adulto"})
        self.assertEqual((r.status_code, r.json()["welcome_pay"], r.json()["ratos"]), (201, 10, before + 10))
        self.assertFalse(r.json()["pay"]["ready"])
        self.assertGreater(r.json()["pay"]["in_hours"], 160)
        self.license_all()
        r2 = self.client.post("/api/pets", json={"name": "Dos", "species": "dog", "sex": "m", "age": "adulto"})
        self.assertEqual((r2.json()["welcome_pay"], r2.json()["ratos"]), (0, before + 10))


class AdminSettingsTest(Base):
    def make_admin(self):
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_admin = 1"))

    def test_only_admins_edit_values(self):
        self.assertEqual(self.client.get("/api/admin/settings").status_code, 403)
        self.assertEqual(self.client.patch("/api/admin/settings", json={"key": "treat_cost", "value": 9}).status_code, 403)
        self.assertFalse(self.client.get("/api/state").json()["admin"])

    def test_user_list_is_admin_only_and_masks_emails(self):
        self.assertEqual(self.client.get("/api/admin/users").status_code, 403)
        self.make_admin()
        r = self.client.get("/api/admin/users")
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["total"], len(d["users"]))
        self.assertTrue(all("***@" in u["email"] or u["email"] == "(invitado)" for u in d["users"]))

    def test_a_changed_value_applies_everywhere_and_is_validated(self):
        self.make_admin()
        self.assertTrue(self.client.get("/api/state").json()["admin"])
        pid = self.adopt()["id"]
        r = self.client.patch("/api/admin/settings", json={"key": "treat_cost", "value": 7})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.pet(pid)["treat_cost"], 7)
        self.assertEqual(self.client.patch("/api/admin/settings", json={"key": "treat_cost", "value": 9999}).status_code, 422)
        self.assertEqual(self.client.patch("/api/admin/settings", json={"key": "nada", "value": 1}).status_code, 404)
        self.client.patch("/api/admin/settings", json={"key": "pay_weekly", "value": 25})
        self.advance(24 * 7 + 1)
        self.assertEqual(self.client.post("/api/pay").json()["got"], 25)
        self.assertIn("25 ratos", self.client.get("/normas").text)
        with self.engine.begin() as c:
            self.assertEqual(c.execute(text("SELECT value FROM kv WHERE `key` = 'cfg:treat_cost'")).scalar(), "7")


class ShopTest(Base):
    def ratos(self):
        return self.client.get("/api/state").json()["ratos"]

    def pantry(self):
        return {p["item"]: p["qty"] for p in self.client.get("/api/shop").json()["pantry"]}

    def empty(self):
        with self.engine.begin() as c:
            c.execute(text("DELETE FROM pantry"))

    def test_basic_actions_consume_a_ration_and_need_stock(self):
        pid = self.adopt()["id"]
        self.empty()
        r = self.act(pid, "food")
        self.assertEqual(r.status_code, 409)
        self.assertIn("ración de emergencia", r.json()["detail"])
        self.assertIn("Súper", self.act(pid, "water").json()["detail"])
        self.assertEqual(self.act(pid, "move").status_code, 200)
        self.stock_up(3)
        self.act(pid, "food")
        self.assertEqual(self.pantry()["food:cat"], 2)
        self.act(pid, "food")
        self.assertEqual(self.pantry()["food:cat"], 1)

    def test_checkout_pays_the_whole_cart_at_once(self):
        pid = self.adopt()["id"]
        self.empty()
        before = self.ratos()
        r = self.client.post("/api/shop/checkout", json={"items": {"food_cat": 2, "water": 1, "chocolate": 1}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["cost"], pets.CFG["price_food"] * 2 + pets.CFG["price_human"])
        self.assertEqual(self.ratos(), before - r.json()["cost"])
        self.assertEqual(self.pantry(), {"food:cat": 2, "water": 1, "bad:chocolate": 1})
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {}}).status_code, 409)
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"zzz": 1}}).status_code, 404)
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"food_cat": 15}}).status_code, 409)
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"food_cat": 7}}).json()["cost"], 7 * pets.CFG["price_food"])

    def test_a_broke_owner_cannot_pay_and_only_essentials_use_the_overdraft(self):
        self.adopt()
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = 1"))
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"food_cat": 1}}).status_code, 200)
        self.assertEqual(self.ratos(), 1 - pets.CFG["price_food"])
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"pizza": 1}}).status_code, 409)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = -20"))
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"food_cat": 1}}).status_code, 409)

    def test_emergency_ration_costs_more_and_adds_one(self):
        pid = self.adopt()["id"]
        self.empty()
        before = self.ratos()
        r = self.client.post("/api/shop/emergency", json={"pet_id": pid, "need": "food"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((self.pantry()["food:cat"], self.ratos()), (1, before - pets.CFG["emergency_price"]))
        self.assertEqual(self.client.post("/api/shop/emergency", json={"pet_id": pid, "need": "water"}).status_code, 409)
        self.assertEqual(self.act(pid, "food").status_code, 200)

    def test_giving_unsuitable_things_poisons_the_pet(self):
        pid = self.adopt()["id"]
        self.client.post("/api/shop/checkout", json={"items": {"chocolate": 1, "food_dog": 1}})
        r = self.client.post(f"/api/pets/{pid}/give", json={"item": "bad:chocolate"})
        self.assertEqual(r.status_code, 200)
        pet = next(p for p in r.json()["pets"] if p["id"] == pid)
        self.assertEqual((pet["state"], pet["illness_name"]), ("ill", "intoxicación"))
        self.assertNotIn("bad:chocolate", self.pantry())
        self.assertEqual(self.client.post(f"/api/pets/{pid}/give", json={"item": "food:dog"}).status_code, 409)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/treat").status_code, 200)
        wrong = self.client.post(f"/api/pets/{pid}/give", json={"item": "food:dog"})
        self.assertEqual(wrong.status_code, 200)

    def test_proper_food_cannot_be_forced_through_give(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.client.post(f"/api/pets/{pid}/give", json={"item": "food:cat"}).status_code, 409)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/give", json={"item": "water"}).status_code, 409)

    def test_the_shop_is_listed_by_type_not_by_species(self):
        self.adopt()
        aisles = self.client.get("/api/shop").json()["aisles"]
        self.assertEqual([a["key"] for a in aisles], ["food", "clean", "pharmacy", "toys", "acc", "services"])
        food = aisles[0]["products"]
        self.assertTrue({"food_cat", "food_dog", "water", "chocolate"} <= {p["key"] for p in food})
        self.assertEqual(set(food[0]), {"key", "icon", "sp", "name", "price"})
        self.assertEqual({p["key"] for p in aisles[4]["products"]}, {"collar", "cage", "hat", "coat"})

    def test_accessories_are_bought_but_never_given_as_food(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"collar": 1}}).status_code, 200)
        self.assertEqual(self.pantry()["acc:collar"], 1)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/give", json={"item": "acc:collar"}).status_code, 409)
        self.assertEqual(self.pet(pid)["state"], "ok")

    def test_the_pantry_indicator_counts_the_days_left(self):
        self.client.post("/api/pets", json={"name": "Uno", "species": "dog", "sex": "m", "age": "adulto"})
        self.empty()
        self.assertEqual(self.client.get("/api/state").json()["pantry"], {"days": 0, "level": "empty"})
        with self.engine.begin() as c:
            uid = c.execute(text("SELECT id FROM users")).scalar()
            for item, q in (("food:dog", 5), ("clean:dog", 8), ("water", 4)):
                c.execute(text("REPLACE INTO pantry (user_id, item, qty) VALUES (:u, :i, :q)"), {"u": uid, "i": item, "q": q})
        self.assertEqual(self.client.get("/api/state").json()["pantry"], {"days": 4, "level": "ok"})
        with self.engine.begin() as c:
            c.execute(text("UPDATE pantry SET qty = 2 WHERE item = 'water'"))
        self.assertEqual(self.client.get("/api/state").json()["pantry"], {"days": 2, "level": "low"})

    def test_prices_are_admin_values_and_appear_in_the_rules(self):
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_admin = 1"))
        r = self.client.patch("/api/admin/settings", json={"key": "price_clean", "value": 4})
        self.assertEqual(r.status_code, 200)
        self.assertIn("higiene 4", self.client.get("/normas").text)
        self.assertEqual(next(p["price"] for a in self.client.get("/api/shop").json()["aisles"] for p in a["products"] if p["key"] == "clean_cat"), 4)


class WalkRewardTest(Base):
    def ratos(self):
        return self.client.get("/api/state").json()["ratos"]

    def test_the_first_walk_of_the_day_earns_one_rato_and_overdoing_it_costs_one(self):
        pets.CFG.update({"reward_move": 1, "penalty_move": 1})
        pid = self.adopt()["id"]
        before = self.ratos()
        r = self.act(pid, "move").json()
        self.assertEqual((r["earned"], self.ratos()), (1, before + 1))
        self.assertEqual(self.pet(pid)["needs"]["move"]["reward"], 0)
        e = self.act(pid, "move").json()
        self.assertEqual((e["excess"], self.ratos()), (True, before))
        texts = [x["text"] for x in self.client.get(f"/api/pets/{pid}/diary").json()["entries"]]
        self.assertTrue(any("Paseo del día: +1" in t for t in texts))
        self.assertTrue(any("−1 ratos" in t for t in texts))

    def test_only_one_reward_a_day_even_for_a_dog_that_walks_twice(self):
        pets.CFG.update({"reward_move": 1})
        pid = self.adopt("dog", "Rex")["id"]
        before = self.ratos()
        self.assertEqual(self.act(pid, "move").json()["earned"], 1)
        self.assertEqual(self.act(pid, "move").json()["earned"], 0)
        self.assertEqual(self.ratos(), before + 1)
        self.advance(25)
        self.assertEqual(self.act(pid, "move").json()["earned"], 1)


class NeglectTest(Base):
    def test_colours_and_the_slow_decline_of_a_neglected_pet(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.pet(pid)["needs"]["food"]["colour"], "mid")
        self.advance(25)
        self.assertEqual(self.pet(pid)["needs"]["food"]["colour"], "low")
        self.advance(24)
        self.assertEqual(self.pet(pid)["needs"]["food"]["colour"], "late")
        self.advance(24)
        self.assertEqual((self.pet(pid)["state"], self.pet(pid)["illness"]), ("ill", "neglect"))
        self.advance(24)
        self.assertEqual(self.pet(pid)["state"], "clinic")

    def test_caring_in_time_prevents_it(self):
        pid = self.adopt()["id"]
        self.advance(70)
        for need in ("food", "water", "clean", "move"):
            self.act(pid, need)
        self.advance(70)
        self.assertEqual(self.pet(pid)["state"], "ok")

    def test_treating_a_neglected_pet_gives_it_a_fresh_start(self):
        pid = self.adopt()["id"]
        self.advance(73)
        self.assertEqual(self.pet(pid)["state"], "ill")
        self.assertEqual(self.client.post(f"/api/pets/{pid}/treat").status_code, 200)
        self.assertEqual(self.pet(pid)["state"], "ok")



class ClinicOutbreakTest(Base):
    def first_outbreak(self, kind, hours_from_now=1):
        with self.engine.begin() as c:
            c.execute(text("DELETE FROM outbreaks"))
            c.execute(text("INSERT INTO outbreaks (kind, starts_at) VALUES (:k, DATE_ADD(:n, INTERVAL :h HOUR)), ('virus', '2099-01-01')"), {"k": kind, "h": hours_from_now, "n": self.gnow()})

    def svc(self, pid, kind, buy=True):
        if buy:
            with self.engine.connect() as c:
                have = c.execute(text("SELECT COALESCE(SUM(qty), 0) FROM pantry WHERE item = :i"), {"i": "med:" + kind}).scalar()
            if not have:
                self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {kind: 1}}).status_code, 200)
        return self.client.post(f"/api/pets/{pid}/clinic/{kind}")

    def test_license_needs_chip_and_vaccine_and_gates_adoption(self):
        pid = self.adopt(licensed=False)["id"]
        st = self.client.get("/api/state").json()
        self.assertFalse(st["adoption"]["allowed"])
        self.assertIn("licencia", st["adoption"]["reason"])
        self.assertEqual(self.svc(pid, "license").status_code, 409)
        self.assertEqual(self.svc(pid, "chip").status_code, 200)
        self.assertEqual(self.svc(pid, "license").status_code, 409)
        self.assertEqual(self.svc(pid, "vaccine").status_code, 200)
        self.assertEqual(self.svc(pid, "chip", buy=False).status_code, 409)
        r = self.svc(pid, "license")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["adoption"]["allowed"])
        self.assertEqual(r.json()["ratos"], 30 - 6 - 4 - 10)

    def test_clinic_needs_the_product_from_the_pharmacy(self):
        pid = self.adopt(licensed=False)["id"]
        r = self.svc(pid, "chip", buy=False)
        self.assertEqual(r.status_code, 409)
        self.assertIn("despensa", r.json()["detail"])
        shop = self.client.get("/api/shop").json()
        pharmacy = next(a for a in shop["aisles"] if a["key"] == "pharmacy")
        self.assertEqual({p["key"] for p in pharmacy["products"]}, {"chip", "vaccine", "license"})
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"chip": 1}}).status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["clinic"]["chip"]["have"], 1)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/give", json={"item": "med:chip"}).status_code, 409)
        self.assertEqual(self.svc(pid, "chip", buy=False).status_code, 200)

    def test_vaccine_expires_when_stage_changes(self):
        pid = self.adopt(age="cria")["id"]
        self.assertTrue(self.svc(pid, "vaccine").json()["pets"][0]["vaccinated"])
        self.advance(24 * 3)
        self.assertFalse(self.client.get("/api/state").json()["pets"][0]["vaccinated"])
        self.assertEqual(self.svc(pid, "vaccine").status_code, 200)

    def test_epidemic_makes_unvaccinated_ill_and_vaccinated_immune(self):
        a = self.adopt(name="Sin", age="adulto")["id"]
        b = self.adopt(name="Con", age="adulto")["id"]
        self.assertEqual(self.svc(b, "vaccine").status_code, 200)
        self.first_outbreak("epidemic")
        self.advance(2)
        pets_ = {p["name"]: p for p in self.client.get("/api/state").json()["pets"]}
        self.assertEqual(pets_["Sin"]["state"], "ill")
        self.assertEqual(pets_["Sin"]["illness"], "epidemic")
        self.assertEqual(pets_["Con"]["state"], "ok")
        self.assertIsNotNone(self.client.get("/api/state").json()["outbreak"])
        self.assertEqual(self.client.post(f"/api/pets/{a}/treat").status_code, 200)

    def test_untreated_epidemic_goes_to_clinic(self):
        self.adopt(name="Sin", age="adulto")
        self.first_outbreak("epidemic")
        self.advance(2)
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["state"], "ill")
        self.advance(49)
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["state"], "clinic")

    def test_chip_keeps_pet_from_being_lost(self):
        pid = self.adopt()["id"]
        self.svc(pid, "chip")
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET state='shelter', state_since=:t"), {"t": self.gnow() - timedelta(days=20)})
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["state"], "shelter")

    def test_a_pet_adopted_after_an_outbreak_is_not_infected_by_it(self):
        self.first_outbreak("epidemic", hours_from_now=-5)
        self.adopt(name="Nueva", age="adulto")
        pet = self.client.get("/api/state").json()["pets"][0]
        self.assertEqual(pet["state"], "ok")

    def test_outbreaks_are_generated_in_the_future(self):
        with self.engine.begin() as c:
            c.execute(text("DELETE FROM outbreaks"))
        self.client.get("/api/state")
        with self.engine.begin() as c:
            n = c.execute(text("SELECT COUNT(*) FROM outbreaks WHERE starts_at > :n"), {"n": self.gnow()}).scalar()
        self.assertGreaterEqual(n, 1)


class LoveTest(Base):
    def love(self, pid, kind):
        return self.client.post(f"/api/pets/{pid}/love/{kind}")

    def test_caress_is_free_and_excess_only_complains(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["affection"], 60)
        r = self.love(pid, "pet")
        self.assertEqual((r.status_code, r.json()["pets"][0]["affection"]), (200, 75))
        self.love(pid, "pet"); self.love(pid, "pet")
        r = self.love(pid, "pet").json()
        self.assertEqual(r["pets"][0]["affection"], 100)
        r = self.love(pid, "pet").json()
        self.assertTrue(r["excess"])
        self.assertIn("mimos", r["phrase"])
        self.assertEqual(r["pets"][0]["state"], "ok")

    def test_ball_game_needs_a_ball_and_one_ball_gives_several_games(self):
        pid = self.adopt()["id"]
        r = self.client.post(f"/api/pets/{pid}/ball/start")
        self.assertEqual(r.status_code, 409)
        self.assertIn("partidas", r.json()["detail"])
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"ball": 1}}).status_code, 200)
        r = self.client.post(f"/api/pets/{pid}/ball/start").json()
        self.assertEqual((r["throws"], r["pets"][0]["toys"]), (5, pets.CFG["ball_games"] - 1))
        self.advance(0.01)
        r = self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 3}).json()
        self.assertEqual((r["hits"], r["gain"], r["pets"][0]["affection"]), (3, 3 * pets.CFG["affection_catch"], 60 + 15))

    def test_ball_game_cannot_be_finished_twice_or_too_fast(self):
        pid = self.adopt()["id"]
        self.client.post("/api/shop/checkout", json={"items": {"ball": 1}})
        self.assertEqual(self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 5}).status_code, 409)
        self.client.post(f"/api/pets/{pid}/ball/start")
        r = self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 5}).json()
        self.assertTrue(r["too_fast"])
        self.assertEqual(r["pets"][0]["affection"], 60)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 5}).status_code, 409)

    def test_ball_game_when_full_only_complains_and_keeps_the_ball(self):
        pid = self.adopt()["id"]
        self.client.post("/api/shop/checkout", json={"items": {"ball": 1}})
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 100, affection_at = :n"), {"n": self.gnow()})
        r = self.client.post(f"/api/pets/{pid}/ball/start").json()
        self.assertTrue(r["excess"])
        self.assertEqual(r["pets"][0]["toys"], pets.CFG["ball_games"])

    def test_affection_falls_with_time_slower_with_company(self):
        a = self.adopt(name="A")["id"]
        self.advance(24)
        self.assertEqual(self.client.get("/api/state").json()["pets"][0]["affection"], 50)
        self.love(a, "pet")
        self.license_all()
        self.adopt(name="B")
        self.advance(24)
        pets_ = {p["name"]: p for p in self.client.get("/api/state").json()["pets"]}
        self.assertEqual(pets_["A"]["affection"], 65 - 6)
        self.assertTrue(pets_["A"]["company"])

    def test_sad_pet_gives_no_walk_reward(self):
        pets.CFG["reward_move"] = 1
        pid = self.adopt()["id"]
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 0"))
        st = self.client.get("/api/state").json()["pets"][0]
        self.assertTrue(st["sad"])
        self.assertEqual(st["needs"]["move"]["reward"], 0)
        before = self.client.get("/api/state").json()["ratos"]
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/move").status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["ratos"], before)


class PlazaBase(Base):
    def other_player(self):
        b = TestClient(self.client.app)
        self.assertEqual(b.post("/api/register", json={"email": "bea@example.com", "password": PW, "alias": "bea"}).status_code, 201)
        return b

    def chipped_pet(self, client, name, species="cat"):
        pet = client.post("/api/pets", json={"name": name, "species": species, "age": "adulto", "sex": "f"}).json()["pets"][-1]
        client.post("/api/shop/checkout", json={"items": {"chip": 1}})
        self.assertEqual(client.post(f"/api/pets/{pet['id']}/clinic/chip").status_code, 200)
        return pet["id"]



    def clone_pets(self, source_id, count, species=None):
        with self.engine.begin() as c:
            cols = [r[0] for r in c.execute(text("SHOW COLUMNS FROM pets")) if r[0] != "id"]
            names = ", ".join(f"`{x}`" for x in cols)
            sel = ", ".join("CONCAT(`name`, :n)" if x == "name" else f"`{x}`" for x in cols)
            for i in range(count):
                c.execute(text(f"INSERT INTO pets ({names}) SELECT {sel} FROM pets WHERE id = :id"), {"n": str(i), "id": source_id})
        if species:
            with self.engine.begin() as c:
                c.execute(text("UPDATE pets SET species = :sp WHERE id % 3 = 0 AND name LIKE 'Rex%'"), {"sp": species})


class PlazaPagingTest(PlazaBase):
    def setUp(self):
        super().setUp()
        self.mine = self.chipped_pet(self.client, "Misi")
        self.bea = self.other_player()
        src = self.chipped_pet(self.bea, "Rex")
        self.clone_pets(src, 29, species="dog")

    def get(self, **q):
        return self.client.get(f"/api/pets/{self.mine}/plaza", params=q).json()

    def test_pages_of_24_with_no_repeats_and_clamped_out_of_range(self):
        p1, p2 = self.get(page=1), self.get(page=2)
        self.assertEqual((len(p1["plaza"]), len(p2["plaza"])), (24, 6))
        self.assertEqual(p1["page"], {"n": 1, "pages": 2, "size": 24, "total": 30, "species": "all"})
        ids = [e["id"] for e in p1["plaza"] + p2["plaza"]]
        self.assertEqual(len(ids), len(set(ids)))
        last = self.get(page=99)
        self.assertEqual(last["page"]["n"], 2)
        self.assertEqual(self.get(page="nope")["page"]["n"], 1)

    def test_species_filter_and_counts_are_real_totals(self):
        d = self.get(species="dog")
        self.assertEqual(d["counts"]["all"], 30)
        self.assertEqual(d["counts"]["dog"], d["page"]["total"])
        self.assertEqual(d["counts"]["dog"] + d["counts"]["cat"], 30)
        self.assertTrue(all(e["species"] == "dog" for e in d["plaza"]))
        self.assertEqual(self.get(species="nonsense")["page"]["species"], "all")

    def test_owners_who_are_online_come_first(self):
        carl = TestClient(self.client.app)
        self.assertEqual(carl.post("/api/register", json={"email": "carl@example.com", "password": PW, "alias": "carl"}).status_code, 201)
        newest = self.chipped_pet(carl, "Zeta")
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET last_seen_at = :n WHERE alias = 'bea'"), {"n": self.gnow()})
            c.execute(text("UPDATE users SET last_seen_at = NULL WHERE alias = 'carl'"))
        first = self.get(page=1)["plaza"]
        self.assertNotIn(newest, [e["id"] for e in first])
        self.assertIn(newest, [e["id"] for e in self.get(page=2)["plaza"]])

    def test_friends_stay_on_top_and_out_of_the_pages(self):
        friend = self.get()["plaza"][0]["id"]
        self.assertEqual(self.client.post(f"/api/pets/{self.mine}/plaza/invite", json={"to": friend}).status_code, 200)
        pend = self.bea.get(f"/api/pets/{friend}/plaza").json()["received"][0]["id"]
        self.assertEqual(self.bea.post(f"/api/plaza/invitations/{pend}/accept").status_code, 200)
        d = self.get()
        self.assertEqual([f["id"] for f in d["friends"]], [friend])
        self.assertNotIn(friend, [e["id"] for e in d["plaza"]])
        self.assertEqual(d["page"]["total"], 29)
        self.assertEqual(d["counts"]["all"], 30)


class PlazaTest(PlazaBase):
    def test_only_chipped_pets_appear_and_need_chip_to_ask(self):
        b = self.other_player()
        mine = self.adopt(name="Misi")["id"]
        theirs = b.post("/api/pets", json={"name": "Luna", "species": "dog", "age": "adulto", "sex": "m"}).json()["pets"][-1]["id"]
        self.assertEqual(self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"], [])
        r = self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        self.assertEqual(r.status_code, 409)
        self.assertIn("xip", r.json()["detail"])
        self.client.post("/api/shop/checkout", json={"items": {"chip": 1}})
        self.client.post(f"/api/pets/{mine}/clinic/chip")
        self.assertEqual(self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs}).status_code, 404)
        b.post("/api/shop/checkout", json={"items": {"chip": 1}})
        self.assertEqual(b.post(f"/api/pets/{theirs}/clinic/chip").status_code, 200)
        seen = self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"]
        self.assertEqual([(e["name"], e["owner"]) for e in seen], [("Luna", "bea")])

    def test_friendship_request_accept_and_unfriend(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        r = self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        self.assertEqual((r.status_code, r.json()["result"]), (200, "sent"))
        self.assertEqual(self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs}).status_code, 409)
        self.assertEqual(b.get("/api/state").json()["plaza_pending"], 1)
        inv = b.get(f"/api/pets/{theirs}/plaza").json()["received"][0]
        self.assertEqual((inv["from"]["name"], inv["to_pet"]["name"]), ("Misi", "Luna"))
        self.assertEqual(self.client.post(f"/api/plaza/invitations/{inv['id']}/accept").status_code, 404)
        r = b.post(f"/api/plaza/invitations/{inv['id']}/accept")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["pets"][0]["friends"], 1)
        self.assertEqual(self.client.get("/api/state").json()["pets"][-1]["friends"], 1)
        names = [e["name"] for e in self.client.get(f"/api/pets/{mine}/plaza").json()["friends"]]
        self.assertEqual(names, ["Luna"])
        self.assertTrue(any("de Luna" in e["text"] for e in self.client.get(f"/api/pets/{mine}/diary").json()["entries"]))
        self.assertEqual(self.client.post(f"/api/pets/{mine}/plaza/unfriend", json={"to": theirs}).status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["pets"][-1]["friends"], 0)

    def test_declined_and_crossed_requests(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        inv = b.get(f"/api/pets/{theirs}/plaza").json()["received"][0]["id"]
        self.assertEqual(b.post(f"/api/plaza/invitations/{inv}/decline").status_code, 200)
        self.assertEqual(b.get("/api/state").json()["plaza_pending"], 0)
        self.assertEqual(b.post(f"/api/pets/{theirs}/plaza/invite", json={"to": mine}).json()["result"], "sent")
        r = self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        self.assertEqual(r.json()["result"], "accepted")


class MeetingTest(PlazaBase):
    def friends(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        for c, pid in ((self.client, mine), (b, theirs)):
            c.post("/api/shop/checkout", json={"items": {"vaccine": 1}})
            self.assertEqual(c.post(f"/api/pets/{pid}/clinic/vaccine").status_code, 200)
        self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        inv = b.get(f"/api/pets/{theirs}/plaza").json()["received"][0]["id"]
        b.post(f"/api/plaza/invitations/{inv}/accept")
        return b, mine, theirs

    def test_virtual_meeting_gives_affection_to_both_and_one_rato_to_the_asker(self):
        b, mine, theirs = self.friends()
        ratos_a, ratos_b = self.client.get("/api/state").json()["ratos"], b.get("/api/state").json()["ratos"]
        r = self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["gain"], r.json()["earned"]), (5, 1))
        self.assertEqual(r.json()["pets"][-1]["affection"], 65)
        self.assertEqual(self.client.get("/api/state").json()["ratos"], ratos_a + 1)
        self.assertEqual(b.get("/api/state").json()["ratos"], ratos_b)
        self.assertEqual(b.get("/api/state").json()["pets"][-1]["affection"], 65)
        again = self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs})
        self.assertEqual(again.status_code, 409)
        self.assertIn("hoy", again.json()["detail"])
        self.advance(25)
        self.assertEqual(self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs}).status_code, 200)

    def test_meeting_needs_vaccine(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        r = self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs})
        self.assertEqual(r.status_code, 409)

    def test_online_meeting_invitation_accept_gives_both_players_ratos(self):
        b, mine, theirs = self.friends()
        b.get("/api/state")
        ra, rb = self.client.get("/api/state").json()["ratos"], b.get("/api/state").json()["ratos"]
        plaza = self.client.get(f"/api/pets/{mine}/plaza").json()
        self.assertTrue(plaza["friends"][0]["online"])
        self.assertEqual(self.client.post(f"/api/pets/{mine}/meet/online", json={"to": theirs}).json()["done"], False)
        inv = b.get("/api/state").json()["meet_invites"]
        self.assertEqual((len(inv), inv[0]["from"]["name"]), (1, "Misi"))
        r = b.post(f"/api/meetings/{inv[0]['id']}/accept")
        self.assertEqual((r.status_code, r.json()["gain"], r.json()["earned"]), (200, 15, 10))
        self.assertEqual(b.get("/api/state").json()["ratos"], rb + 10)
        self.assertEqual(self.client.get("/api/state").json()["ratos"], ra + 10)
        self.assertEqual(self.client.get("/api/state").json()["pets"][-1]["affection"], 75)
        self.assertEqual(b.get("/api/state").json()["meet_invites"], [])

    def test_online_meeting_needs_the_friend_online_and_expires(self):
        b, mine, theirs = self.friends()
        self.advance(1)
        r = self.client.post(f"/api/pets/{mine}/meet/online", json={"to": theirs})
        self.assertEqual(r.status_code, 409)
        self.assertIn("en línea", r.json()["detail"])
        b.get("/api/state")
        self.assertEqual(self.client.post(f"/api/pets/{mine}/meet/online", json={"to": theirs}).status_code, 200)
        inv = b.get("/api/state").json()["meet_invites"][0]["id"]
        self.advance(0.1)
        self.assertEqual(b.post(f"/api/meetings/{inv}/accept").status_code, 404)


class NotificationTest(PlazaBase):
    def test_friend_request_and_meeting_leave_notifications(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        self.assertEqual(b.get("/api/state").json()["unread"], 0)
        self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        st = b.get("/api/state").json()
        self.assertEqual(st["unread"], 1)
        items = b.get("/api/notifications").json()["items"]
        self.assertIn("quiere ser amiga de Luna", items[0]["text"])
        self.assertEqual(self.client.get("/api/state").json()["unread"], 0)
        r = b.post("/api/notifications/read").json()
        self.assertEqual((r["unread"], r["items"][0]["read"]), (0, True))
        self.assertEqual(b.get("/api/state").json()["unread"], 0)

    def test_neglect_while_away_notifies_the_owner(self):
        self.adopt(name="Misi")
        self.assertEqual(self.client.get("/api/state").json()["unread"], 0)
        self.advance(24 * 4)
        st = self.client.get("/api/state").json()
        self.assertGreaterEqual(st["unread"], 1)
        self.assertTrue(any("Misi:" in n["text"] for n in self.client.get("/api/notifications").json()["items"]))

    def test_notifications_are_private_and_limited(self):
        b = self.other_player()
        self.adopt(name="Misi")
        import notify as nf
        with self.engine.begin() as c:
            uid = c.execute(text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
        with Session(self.engine) as s:
            for i in range(nf.KEEP + 10):
                nf.send(s, uid, "x", f"n{i}", datetime(2026, 1, 1))
            s.commit()
        self.assertEqual(len(self.client.get("/api/notifications").json()["items"]), nf.KEEP)
        self.assertEqual(b.get("/api/notifications").json()["items"], [])


class PushTest(Base):
    SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc123", "keys": {"p256dh": "B" * 40, "auth": "a" * 20}}

    def test_service_worker_is_served_from_the_root(self):
        r = self.client.get("/sw.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("javascript", r.headers["content-type"])
        self.assertIn("showNotification", r.text)

    def test_push_is_off_until_the_server_has_keys(self):
        cfg = self.client.get("/api/push/config").json()
        self.assertEqual((cfg["enabled"], cfg["devices"]), (False, 0))
        self.assertEqual(self.client.post("/api/push/subscribe", json=self.SUB).status_code, 409)

    def test_subscribe_validates_and_limits_devices(self):
        import os
        os.environ.update({"MASCOTAS2_VAPID_PRIVATE": "x", "MASCOTAS2_VAPID_PUBLIC": "pub", "MASCOTAS2_VAPID_SUB": "mailto:a@example.com"})
        try:
            self.assertEqual(self.client.get("/api/push/config").json()["key"], "pub")
            bad = {**self.SUB, "endpoint": "https://evil.example.com/x"}
            self.assertEqual(self.client.post("/api/push/subscribe", json=bad).status_code, 422)
            self.assertEqual(self.client.post("/api/push/subscribe", json=self.SUB).json()["devices"], 1)
            self.assertEqual(self.client.post("/api/push/subscribe", json=self.SUB).json()["devices"], 1)
            for i in range(7):
                self.client.post("/api/push/subscribe", json={**self.SUB, "endpoint": f"https://fcm.googleapis.com/fcm/send/n{i}"})
            self.assertEqual(self.client.get("/api/push/config").json()["devices"], 5)
            self.assertEqual(self.client.post("/api/push/unsubscribe", json={"endpoint": "https://fcm.googleapis.com/fcm/send/n6"}).json()["devices"], 4)
        finally:
            for k in ("MASCOTAS2_VAPID_PRIVATE", "MASCOTAS2_VAPID_PUBLIC", "MASCOTAS2_VAPID_SUB"):
                os.environ.pop(k, None)


class CalendarDayTest(Base):
    def test_day_changes_at_midnight_madrid_whatever_the_hour_of_the_care(self):
        pid = self.adopt()["id"]
        self.advance(11.8)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/food").json()["excess"], False)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/food").json()["excess"], True)
        self.advance(0.5)
        r = self.client.post(f"/api/pets/{pid}/act/food").json()
        self.assertEqual(r["excess"], False)
        self.assertEqual(r["pets"][0]["needs"]["food"]["done"], 1)

    def test_same_day_care_does_not_reset_before_midnight(self):
        pid = self.adopt()["id"]
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/food").json()["excess"], False)
        self.advance(11)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/food").json()["excess"], True)

    def test_meetings_limit_resets_at_midnight(self):
        b = TestClient(self.client.app)
        self.assertEqual(b.post("/api/register", json={"email": "bea@example.com", "password": PW, "alias": "bea"}).status_code, 201)
        self.assertEqual(pets.day_start(datetime(2026, 12, 20, 10, 0)), datetime(2026, 12, 19, 23, 0))
        self.assertEqual(pets.day_start(datetime(2026, 7, 20, 10, 0)), datetime(2026, 7, 19, 22, 0))


class TesterClockTest(Base):
    def test_only_flagged_accounts_can_advance_the_clock(self):
        self.assertEqual(self.client.post("/api/test/advance", json={"hours": 1}).status_code, 403)
        self.assertFalse(self.client.get("/api/state").json()["tester"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_tester = 1"))
        before = self.client.get("/api/state").json()["clock_offset_h"]
        r = self.client.post("/api/test/advance", json={"hours": 24})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["clock_offset_h"], round(before + 24, 2))
        self.assertEqual(self.client.post("/api/test/advance", json={"hours": -5}).status_code, 422)
        self.assertEqual(self.client.post("/api/test/advance", json={"hours": 24 * 15}).status_code, 422)


class HolidayTest(Base):
    def buy(self, n: int):
        r = self.client.post("/api/shop/checkout", json={"items": {"holiday": n}})
        self.assertEqual(r.status_code, 200)

    def go(self, pid: int, days: int, buy: bool = True):
        if buy and days >= 1:
            have = next((p for p in self.client.get("/api/state").json()["pets"] if p["id"] == pid), None)["holiday"]["have"]
            if have < days:
                self.buy(days - have)
        return self.client.post(f"/api/pets/{pid}/holiday", json={"days": days})

    def ratos(self) -> int:
        return self.client.get("/api/state").json()["ratos"]

    def test_holiday_days_are_bought_at_the_shop_and_freeze_the_pet(self):
        pid = self.adopt()["id"]
        before = self.ratos()
        self.assertGreaterEqual(self.go(pid, 7, buy=False).status_code, 400)
        self.buy(7)
        self.assertEqual(self.ratos(), before - 7 * pets.CFG["pause_cost_day"])
        self.assertEqual(self.pet(pid)["holiday"]["have"], 7)
        self.assertEqual(self.go(pid, 7).status_code, 200)
        self.assertEqual(self.ratos(), before - 7 * pets.CFG["pause_cost_day"])
        self.assertEqual(self.pet(pid)["holiday"]["have"], 0)
        self.assertTrue(self.pet(pid)["holiday"]["on"])
        self.advance(100)
        p = self.pet(pid)
        self.assertEqual(p["state"], "ok")
        self.assertTrue(p["holiday"]["on"])
        self.assertGreaterEqual(self.act(pid, "food").status_code, 400)

    def test_back_from_holiday_the_needs_start_fresh(self):
        pid = self.adopt()["id"]
        self.go(pid, 3)
        self.advance(24 * 3 + 2)
        p = self.pet(pid)
        self.assertFalse(p["holiday"]["on"])
        self.assertEqual((p["state"], p["needs"]["food"]["colour"]), ("ok", "mid"))
        self.assertEqual(self.act(pid, "food").status_code, 200)

    def test_limits_money_and_state(self):
        pid = self.adopt()["id"]
        self.assertGreaterEqual(self.go(pid, 0).status_code, 400)
        self.assertGreaterEqual(self.go(pid, pets.CFG["pause_max_days"] + 1, buy=False).status_code, 400)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = 2"))
        self.assertGreaterEqual(self.client.post("/api/shop/checkout", json={"items": {"holiday": 5}}).status_code, 400)
        self.assertGreaterEqual(self.go(pid, 5, buy=False).status_code, 400)
        self.assertFalse(self.pet(pid)["holiday"]["on"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = 50"))
        self.buy(1)
        self.advance(73)
        self.assertGreaterEqual(self.go(pid, 1).status_code, 400)

    def test_coming_back_early_and_the_waiting_period(self):
        pid = self.adopt()["id"]
        self.go(pid, 10)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/holiday/stop").status_code, 200)
        self.assertFalse(self.pet(pid)["holiday"]["on"])
        again = self.go(pid, 2)
        self.assertGreaterEqual(again.status_code, 400)
        self.assertIn("días", again.json()["detail"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET pause_ended_at = :t"), {"t": self.gnow() - timedelta(days=pets.CFG["pause_cooldown_days"] + 1)})
        self.assertEqual(self.go(pid, 2).status_code, 200)

    def test_an_outbreak_during_the_holiday_does_not_catch_the_pet(self):
        pid = self.adopt()["id"]
        self.go(pid, 5)
        with self.engine.begin() as c:
            c.execute(text("INSERT INTO outbreaks (kind, starts_at) VALUES ('epidemic', :t)"), {"t": self.gnow() + timedelta(days=2)})
        self.advance(24 * 6)
        p = self.pet(pid)
        self.assertEqual((p["state"], p["holiday"]["on"]), ("ok", False))

    def test_a_pet_on_holiday_gets_no_clinic_services(self):
        a = self.adopt()["id"]
        self.go(a, 3)
        self.assertEqual(self.pet(a)["holiday"]["on"], True)
        self.assertEqual(self.client.post(f"/api/pets/{a}/clinic/chip").status_code >= 400, True)


class ReminderTest(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.pid = self.adopt()["id"]
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = :n, last_seen_at = NULL"), {"n": self.gnow()})

    def scan(self) -> int:
        import reminders
        from sqlalchemy.orm import Session

        with Session(self.engine) as s:
            return reminders.scan(s, self.gnow(), datetime.now(timezone.utc).replace(tzinfo=None), lambda *a: self.sent.append(a), "https://x.test")

    def test_one_email_when_two_days_pass_without_care(self):
        self.assertEqual(self.scan(), 0)
        self.advance(49)
        self.assertEqual(self.scan(), 1)
        self.assertEqual(self.scan(), 0)
        to, subject, body = self.sent[0]
        self.assertEqual(to, "ana@example.com")
        self.assertIn("Misi", subject)
        self.assertIn("https://x.test/", body)

    def test_not_after_the_pet_is_ill_nor_when_opted_out_nor_on_holiday(self):
        self.advance(80)
        self.assertEqual(self.scan(), 0)
        pid2 = self.adopt(name="Tom")["id"]
        self.assertEqual(self.client.post("/api/account/reminders", json={"on": False}).json()["mail_reminders"], False)
        self.advance(49)
        self.assertEqual(self.scan(), 0)
        self.client.post("/api/account/reminders", json={"on": True})
        self.client.post("/api/shop/checkout", json={"items": {"holiday": 5}})
        self.assertEqual(self.client.post(f"/api/pets/{pid2}/holiday", json={"days": 5}).status_code, 200)
        self.assertEqual(self.scan(), 0)

    def test_a_new_episode_sends_a_new_email(self):
        self.advance(49)
        self.assertEqual(self.scan(), 1)
        self.advance(1)
        for need in ("food", "water", "clean", "move"):
            self.act(self.pid, need)
        self.advance(49)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET last_seen_at = NULL"))
        self.assertEqual(self.scan(), 1)

    def test_not_when_the_player_was_just_here(self):
        self.advance(49)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET last_seen_at = :n"), {"n": self.gnow()})
        self.assertEqual(self.scan(), 0)

    def test_the_game_clock_offset_does_not_hide_the_player_from_the_reminders(self):
        self.advance(72)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET last_seen_at = :n"), {"n": self.gnow() - timedelta(hours=10)})
        self.advance(40)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET baseline_at = :n"), {"n": self.gnow() - timedelta(hours=50)})
        self.assertEqual(self.scan(), 1)


class GroomTest(Base):
    def buy(self, n: int = 1):
        r = self.client.post("/api/shop/checkout", json={"items": {"groom": n}})
        self.assertEqual(r.status_code, 200)

    def groom(self, pid: int, buy: bool = True):
        if buy:
            self.buy()
        return self.client.post(f"/api/pets/{pid}/groom")

    def test_grooming_costs_ratos_and_raises_affection(self):
        pid = self.adopt()["id"]
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 40, affection_at = :n"), {"n": self.gnow()})
        before = self.client.get("/api/state").json()["ratos"]
        self.assertGreaterEqual(self.groom(pid, buy=False).status_code, 400)
        self.assertEqual(self.client.get("/api/state").json()["ratos"], before)
        self.assertEqual(self.groom(pid).status_code, 200)
        p = self.pet(pid)
        self.assertEqual(self.client.get("/api/state").json()["ratos"], before - pets.CFG["groom_cost"])
        self.assertEqual(p["affection"], 60)
        self.assertTrue(p["groomed"])

    def test_groomed_pet_loses_less_affection_and_the_effect_ends(self):
        pid = self.adopt()["id"]
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 50, affection_at = :n"), {"n": self.gnow()})
        self.groom(pid)
        self.advance(24)
        slowed = self.pet(pid)["affection"]
        self.assertEqual(slowed, 70 - (pets.CFG["affection_decay"] - pets.CFG["groom_slow"]))
        self.advance(24 * 3)
        self.assertFalse(self.pet(pid)["groomed"])

    def test_waiting_period_and_state_limits(self):
        pid = self.adopt()["id"]
        self.groom(pid)
        again = self.groom(pid)
        self.assertGreaterEqual(again.status_code, 400)
        self.assertIn("peluquería", again.json()["detail"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET groomed_at = :t"), {"t": self.gnow() - timedelta(days=pets.CFG["groom_cooldown_days"] + 1)})
        self.assertEqual(self.groom(pid).status_code, 200)

    def test_not_without_ratos_nor_on_holiday(self):
        pid = self.adopt()["id"]
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = 1"))
        self.assertGreaterEqual(self.client.post("/api/shop/checkout", json={"items": {"groom": 1}}).status_code, 400)
        self.assertGreaterEqual(self.groom(pid, buy=False).status_code, 400)
        self.assertFalse(self.pet(pid)["groomed"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET ratos = 50"))
        self.client.post("/api/shop/checkout", json={"items": {"holiday": 2}})
        self.client.post(f"/api/pets/{pid}/holiday", json={"days": 2})
        self.assertGreaterEqual(self.groom(pid).status_code, 400)


class SchoolBase(Base):
    def setUp(self):
        super().setUp()
        import school

        self._show = school.SHOW_SECONDS
        school.SHOW_SECONDS = 0
        self.addCleanup(setattr, school, "SHOW_SECONDS", self._show)
        self.pid = self.adopt()["id"]

    def buy(self, n: int = 1):
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"school": n}}).status_code, 200)

    def start(self, order="sit"):
        return self.client.post(f"/api/pets/{self.pid}/school/start", json={"order": order})

    def finish(self, answer):
        return self.client.post(f"/api/pets/{self.pid}/school/finish", json={"answer": answer})

    def play(self, order="sit", mistakes=0):
        r = self.start(order)
        self.assertEqual(r.status_code, 200)
        seq = r.json()["game"]["sequence"]
        answer = [(g + 1) % 4 if i < mistakes else g for i, g in enumerate(seq)]
        return self.finish(answer).json()["result"]

    def new_day(self):
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET schooled_at = :t"), {"t": self.gnow() - timedelta(days=1)})

class SchoolTest(SchoolBase):
    def test_a_class_needs_a_ticket_and_the_right_order(self):
        before = self.client.get("/api/state").json()["ratos"]
        self.assertGreaterEqual(self.start().status_code, 400)
        self.buy()
        self.assertEqual(self.client.get("/api/state").json()["ratos"], before - pets.CFG["school_cost"])
        self.assertGreaterEqual(self.start("jump").status_code, 400)
        r = self.start()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["game"]["sequence"]), 3)
        self.assertEqual(self.pet(self.pid)["school"]["have"], 0)

    def test_passing_counts_even_with_one_mistake_and_gives_affection(self):
        self.buy(2)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 40, affection_at = :n"), {"n": self.gnow()})
        res = self.play(mistakes=1)
        self.assertTrue(res["passed"])
        sit = next(o for o in self.pet(self.pid)["school"]["orders"] if o["key"] == "sit")
        self.assertEqual(sit["passes"], 1)
        self.assertEqual(self.pet(self.pid)["affection"], 45)
        self.assertGreaterEqual(self.start().status_code, 400)

    def test_failing_gives_no_progress_but_never_punishes(self):
        self.buy()
        res = self.play(mistakes=2)
        self.assertFalse(res["passed"])
        sit = next(o for o in self.pet(self.pid)["school"]["orders"] if o["key"] == "sit")
        self.assertEqual(sit["passes"], 0)
        self.assertEqual(self.pet(self.pid)["state"], "ok")

    def test_learning_an_order_and_the_diploma(self):
        self.buy(3)
        for _ in range(3):
            self.play()
            self.new_day()
        sit = next(o for o in self.pet(self.pid)["school"]["orders"] if o["key"] == "sit")
        self.assertTrue(sit["learned"])
        self.assertFalse(self.pet(self.pid)["diploma"])
        with self.engine.begin() as c:
            for key in ("paw", "stay", "come"):
                c.execute(text("INSERT INTO school_skills (pet_id, skill, passes, learned_at) VALUES (:p, :k, 3, :n)"), {"p": self.pid, "k": key, "n": self.gnow()})
            c.execute(text("DELETE FROM school_skills WHERE skill = 'sit'"))
            c.execute(text("INSERT INTO school_skills (pet_id, skill, passes) VALUES (:p, 'sit', 2)"), {"p": self.pid})
        self.buy()
        res = self.play()
        self.assertTrue(res["learned"] and res["diploma"])
        self.assertTrue(self.pet(self.pid)["diploma"])

    def test_not_when_sad_or_on_holiday_and_too_fast_does_not_count(self):
        self.buy(2)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 0, affection_at = :n"), {"n": self.gnow()})
        self.assertGreaterEqual(self.start().status_code, 400)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 80, affection_at = :n"), {"n": self.gnow()})
        import school

        school.SHOW_SECONDS = 600
        r = self.start()
        self.assertEqual(r.status_code, 200)
        res = self.finish(r.json()["game"]["sequence"]).json()["result"]
        self.assertTrue(res["too_fast"] and not res["passed"])


class SchoolTimingTest(SchoolBase):
    def taps_for(self, g, hits):
        import school

        taps, last = [], 0
        for i in range(3):
            ms, margin = last + 500, school.LAG_SECONDS / g["trip"]
            while True:
                p = school.marker(ms, g["trip"])
                inside = g["zones"][i] - margin <= p <= g["zones"][i] + g["width"] + margin
                near = g["zones"][i] - margin - 0.1 <= p <= g["zones"][i] + g["width"] + margin + 0.1
                if (inside and p >= g["zones"][i] and p <= g["zones"][i] + g["width"]) if i < hits else not near:
                    break
                ms += 10
            taps.append(ms)
            last = ms
        return taps

    def run_class(self, order="stay", hits=3, wait=True):
        r = self.start(order)
        self.assertEqual(r.status_code, 200)
        g = r.json()["game"]
        self.assertEqual(g["kind"], "timing")
        taps = self.taps_for(g, hits)
        if wait:
            with self.engine.begin() as c:
                data = json.loads(c.execute(text("SELECT value FROM kv WHERE `key` LIKE 'school:%'")).scalar())
                data["at"] = (self.gnow() - timedelta(seconds=taps[-1] / 1000 + 1)).isoformat()
                c.execute(text("UPDATE kv SET value = :v WHERE `key` LIKE 'school:%'"), {"v": json.dumps(data)})
        return self.finish(taps).json()["result"]

    def test_timing_orders_are_playable_and_use_a_bar(self):
        self.buy(2)
        for key in ("stay", "come"):
            o = next(o for o in self.pet(self.pid)["school"]["orders"] if o["key"] == key)
            self.assertTrue(o["playable"])
        g = self.start("stay").json()["game"]
        self.assertEqual((g["tries"], g["trip"], g["width"]), (3, 1.2, 0.3))
        self.assertEqual(len(g["zones"]), 3)

    def test_three_hits_or_two_pass_but_one_does_not(self):
        self.buy(3)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET affection = 40, affection_at = :n"), {"n": self.gnow()})
        res = self.run_class(hits=3)
        self.assertTrue(res["passed"] and res["mistakes"] == 0)
        self.new_day()
        self.assertTrue(self.run_class(hits=2)["passed"])
        self.new_day()
        res = self.run_class(hits=1)
        self.assertFalse(res["passed"])
        stay = next(o for o in self.pet(self.pid)["school"]["orders"] if o["key"] == "stay")
        self.assertEqual(stay["passes"], 2)

    def test_taps_that_are_too_quick_do_not_count(self):
        self.buy()
        res = self.run_class(wait=False)
        self.assertTrue(res["too_fast"] and not res["passed"])

    def test_the_green_zone_shrinks_with_each_pass_down_to_a_minimum(self):
        import school

        self.assertEqual(school.zone_width("stay", 0), 0.30)
        self.assertEqual(school.zone_width("come", 0), 0.22)
        self.assertEqual(school.zone_width("stay", 2), 0.24)
        self.assertEqual(school.zone_width("come", 3), 0.13)
        self.assertEqual(school.zone_width("come", 9), 0.12)

    def test_marker_is_a_triangle_wave(self):
        import school

        self.assertEqual(school.marker(0, 1.0), 0)
        self.assertEqual(school.marker(1000, 1.0), 1)
        self.assertAlmostEqual(school.marker(1500, 1.0), 0.5)
        self.assertAlmostEqual(school.marker(2000, 1.0), 0)


class AchievementsTest(PlazaBase):
    def setUp(self):
        super().setUp()
        self.mine = self.chipped_pet(self.client, "Misi")
        self.bea = self.other_player()
        self.theirs = self.chipped_pet(self.bea, "Rex")

    def view(self, client, pid):
        r = client.get(f"/api/pets/{pid}/plaza")
        self.assertEqual(r.status_code, 200)
        return r.json()

    def keys(self, pid):
        with self.engine.begin() as c:
            return {r[0] for r in c.execute(text("SELECT `key` FROM achievements WHERE pet_id = :p"), {"p": pid})}

    def sql(self, q, **p):
        with self.engine.begin() as c:
            c.execute(text(q), p)

    def test_home_days_accessories_and_affection_are_granted_once(self):
        self.sql("UPDATE events SET at = :t WHERE pet_id = :p AND kind = 'adopted'", t=self.gnow() - timedelta(days=101), p=self.mine)
        self.sql("UPDATE pets SET accessories = 'collar,hat', affection = 100, affection_at = :n WHERE id = :p", n=self.gnow(), p=self.mine)
        self.view(self.client, self.mine)
        got = self.keys(self.mine)
        self.assertTrue({"home_30", "home_100", "acc_1", "acc_2", "affection_100"} <= got)
        self.assertNotIn("home_365", got)
        self.view(self.client, self.mine)
        self.assertEqual(self.keys(self.mine), got)

    def test_friendship_and_pong_wins_count(self):
        self.sql("INSERT INTO invitations (from_pet_id, to_pet_id, status, created_at) VALUES (:a, :b, 'accepted', :n)", a=self.mine, b=self.theirs, n=self.gnow())
        with Session(self.engine) as s:
            s.add(db.PongGame(from_pet_id=self.mine, to_pet_id=self.theirs, status="done", created_at=self.gnow(), done_at=self.gnow(), winner="a", counted=True))
            s.add(db.PongGame(from_pet_id=self.theirs, to_pet_id=self.mine, status="done", created_at=self.gnow(), done_at=self.gnow(), winner="a", counted=True))
            s.commit()
        self.view(self.client, self.mine)
        self.assertEqual(self.keys(self.mine), {"friend_1", "pong_win_1"})
        self.view(self.bea, self.theirs)
        self.assertEqual(self.keys(self.theirs), {"friend_1", "pong_win_1"})

    def test_news_show_recent_chipped_pets_only_and_newest_first(self):
        self.sql("UPDATE pets SET accessories = 'hat' WHERE id = :p", p=self.mine)
        self.view(self.client, self.mine)
        self.sql("INSERT INTO achievements (pet_id, `key`, at) VALUES (:p, 'diploma', :t)", p=self.mine, t=self.gnow() + timedelta(minutes=0))
        news = self.view(self.bea, self.theirs)["news"]
        self.assertIn("acc_1", [n["key"] for n in news if n["pet"] == "Misi"])
        self.assertTrue(all(not n["mine"] for n in news if n["pet"] == "Misi"))
        self.assertTrue(all(n["owner"] == "ana" for n in news if n["pet"] == "Misi"))
        self.sql("UPDATE achievements SET at = :t", t=self.gnow() - timedelta(days=61))
        self.assertEqual(self.view(self.bea, self.theirs)["news"], [])
        self.sql("UPDATE achievements SET at = :t", t=self.gnow())
        self.sql("UPDATE pets SET chip_at = NULL WHERE id = :p", p=self.mine)
        self.assertFalse([n for n in self.view(self.bea, self.theirs)["news"] if n["pet"] == "Misi"])

    def test_neighbourhood_pets_never_get_medals(self):
        import achievements
        import residents

        with Session(self.engine) as s:
            residents.setup(s, "x", self.gnow())
            s.commit()
            owner = s.scalar(select(db.User).where(db.User.email == residents.RESIDENTS_EMAIL))
            res = s.scalars(select(db.Pet).where(db.Pet.user_id == owner.id)).first()
            res_id = res.id
            res.affection, res.affection_at = 100, self.gnow()
            s.commit()
            achievements.check(s, res, self.gnow())
            achievements.grant(s, res, "friend_1", self.gnow())
            s.commit()
        self.assertEqual(self.keys(res_id), set())
        self.sql("INSERT INTO achievements (pet_id, `key`, at) VALUES (:p, 'friend_1', :t)", p=res_id, t=self.gnow())
        with Session(self.engine) as s:
            achievements.backfill(s, self.gnow())
        self.assertEqual(self.keys(res_id), set())
        self.sql("INSERT INTO achievements (pet_id, `key`, at) VALUES (:p, 'friend_1', :t)", p=res_id, t=self.gnow())
        self.assertFalse([n for n in self.view(self.bea, self.theirs)["news"] if n["key"] == "friend_1"])

    def test_news_are_limited_to_twenty(self):
        import achievements

        for i in range(25):
            self.sql("INSERT INTO achievements (pet_id, `key`, at) VALUES (:p, :k, :t)", p=self.mine, k=f"x{i}", t=self.gnow() - timedelta(minutes=i))
        with Session(self.engine) as s:
            n = len(achievements.news(s, s.scalars(select(db.User).limit(1)).one(), self.gnow()))
        self.assertEqual(n, achievements.NEWS_MAX)

    def test_each_tile_carries_up_to_three_medals_newest_first(self):
        for i, k in enumerate(["acc_1", "friend_1", "home_30", "diploma"]):
            self.sql("INSERT INTO achievements (pet_id, `key`, at) VALUES (:p, :k, :t)", p=self.mine, k=k, t=self.gnow() - timedelta(hours=4 - i))
        entry = next(e for e in self.view(self.bea, self.theirs)["plaza"] if e["id"] == self.mine)
        self.assertEqual(entry["medals"], ["diploma", "home_30", "friend_1"])

    def test_backfill_gives_old_medals_without_flooding_the_news_and_runs_once(self):
        import achievements

        self.sql("UPDATE pets SET accessories = 'hat' WHERE id = :p", p=self.mine)
        self.sql("DELETE FROM kv WHERE `key` = :k", k=achievements.BACKFILL_FLAG)
        with Session(self.engine) as s:
            achievements.backfill(s, self.gnow())
        self.assertIn("acc_1", self.keys(self.mine))
        self.assertEqual(self.view(self.bea, self.theirs)["news"], [])
        self.sql("DELETE FROM achievements")
        with Session(self.engine) as s:
            achievements.backfill(s, self.gnow())
        self.assertEqual(self.keys(self.mine), set())


class LandingTest(Base):
    def test_the_first_page_says_what_the_game_is(self):
        page = self.client.get("/").text
        self.assertIn('id="welcome"', page)
        self.assertIn("Cuidar también se juega.", page)
        self.assertIn('property="og:description" content="Cuidar también se juega.', page)


class PauseTest(Base):
    def test_a_second_care_waits_for_the_pause_to_end(self):
        pets.CFG["action_pause_seconds"] = 30
        pid = self.adopt()["id"]
        r = self.client.post(f"/api/pets/{pid}/act/food")
        self.assertEqual(r.status_code, 200)
        busy = r.json()["pets"][0]["busy"]
        self.assertEqual((busy["need"], busy["pause"]), ("food", 30))
        self.assertGreater(busy["seconds_left"], 0)
        for need in ("water", "food"):
            blocked = self.client.post(f"/api/pets/{pid}/act/{need}")
            self.assertEqual(blocked.status_code, 409)
            self.assertIn("comiendo", blocked.json()["detail"])
        self.advance(40 / 3600)
        self.assertIsNone(self.client.get("/api/state").json()["pets"][0]["busy"])
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/water").status_code, 200)

    def test_caresses_share_the_pause_with_the_cares(self):
        pets.CFG["action_pause_seconds"] = 30
        pid = self.adopt()["id"]
        r = self.client.post(f"/api/pets/{pid}/love/pet")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["pets"][0]["busy"]["need"], "pet")
        blocked = self.client.post(f"/api/pets/{pid}/act/food")
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("caricias", blocked.json()["detail"])
        self.assertEqual(self.client.post(f"/api/pets/{pid}/love/pet").status_code, 409)
        self.advance(40 / 3600)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/food").status_code, 200)
        again = self.client.post(f"/api/pets/{pid}/love/pet")
        self.assertEqual(again.status_code, 409)
        self.assertIn("comiendo", again.json()["detail"])

    def test_pause_is_per_pet_and_zero_disables_it(self):
        pets.CFG["action_pause_seconds"] = 30
        pid = self.adopt()["id"]
        self.client.post(f"/api/pets/{pid}/act/food")
        pets.CFG["action_pause_seconds"] = 0
        self.assertEqual(self.client.post(f"/api/pets/{pid}/act/water").status_code, 200)


class TestPingTest(PlazaBase):
    def test_ping_reaches_the_other_tester_only(self):
        b = self.other_player()
        self.assertEqual(self.client.post("/api/test/ping").status_code, 403)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_tester = 1 WHERE email = 'ana@example.com'"))
        self.assertEqual(self.client.post("/api/test/ping").status_code, 409)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_tester = 1"))
        self.assertEqual(self.client.post("/api/test/ping").json()["sent"], 1)
        items = b.get("/api/notifications").json()["items"]
        self.assertEqual((len(items), "Aviso de prueba" in items[0]["text"]), (1, True))
        self.assertEqual(self.client.get("/api/notifications").json()["items"], [])


class PongTest(PlazaBase):
    friends = MeetingTest.friends

    def setUp(self):
        super().setUp()
        import pong
        self.pong = pong
        self.t = 1000.0
        pong.clock = lambda: self.t
        self.addCleanup(setattr, pong, "clock", time.time)
        self.saved_cfg = dict(pets.CFG)
        pets.CFG["pong_points"] = 2
        self.addCleanup(lambda: (pets.CFG.clear(), pets.CFG.update(self.saved_cfg)))

    def start(self):
        b, mine, theirs = self.friends()
        self.client.get("/api/state")
        b.get("/api/state")
        return b, mine, theirs, *self.open_game(b, mine, theirs)

    def open_game(self, b, mine, theirs):
        r = self.client.post(f"/api/pets/{mine}/pong", json={"to": theirs})
        self.assertEqual(r.status_code, 200, r.text)
        invites = b.get("/api/state").json()["pong_invites"]
        self.assertEqual(len(invites), 1)
        gid = invites[0]["id"]
        self.assertEqual(b.post(f"/api/pong/{gid}/accept").status_code, 200)
        return gid, b.get("/api/state").json()["pong_game"]

    def play(self, gid, b, a_policy, b_policy, steps=2000):
        va = vb = {"ball": {"x": 0.5}, "round": 1}
        for _ in range(steps):
            self.t += 0.12
            va = self.client.post(f"/api/pong/{gid}/move", json={"x": a_policy(va)}).json()
            vb = b.post(f"/api/pong/{gid}/move", json={"x": b_policy(vb)}).json()
            if va["status"] == "done":
                return va, vb
        self.fail("the game never ended")

    @staticmethod
    def track(v):
        return v["ball"]["x"]

    @staticmethod
    def dodge(v):
        return 0.0 if v["ball"]["x"] > 0.5 else 1.0

    def balances(self, b):
        return self.client.get("/api/state").json(), b.get("/api/state").json()

    def test_physics_bounce_and_miss(self):
        g = db.PongGame(id=1, from_pet_id=1, to_pet_id=2, ball_x=0.5, ball_y=0.99, vx=0.0, vy=0.55, pad_a=0.5, pad_b=0.5)
        self.assertIsNone(self.pong.step(g, 0.05))
        self.assertLess(g.vy, 0)
        g = db.PongGame(id=1, from_pet_id=1, to_pet_id=2, ball_x=0.9, ball_y=0.99, vx=0.0, vy=0.55, pad_a=0.1, pad_b=0.5)
        self.assertEqual(self.pong.step(g, 0.05), "b")
        g = db.PongGame(id=1, from_pet_id=1, to_pet_id=2, ball_x=0.9, ball_y=0.01, vx=0.0, vy=-0.55, pad_a=0.5, pad_b=0.1)
        self.assertEqual(self.pong.step(g, 0.05), "a")

    def test_invitation_needs_friends(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        r = self.client.post(f"/api/pets/{mine}/pong", json={"to": theirs})
        self.assertEqual(r.status_code, 409)

    def test_decline_and_no_double_invitation(self):
        b, mine, theirs = self.friends()
        self.client.get("/api/state")
        b.get("/api/state")
        self.assertEqual(self.client.post(f"/api/pets/{mine}/pong", json={"to": theirs}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/pets/{mine}/pong", json={"to": theirs}).status_code, 409)
        gid = b.get("/api/state").json()["pong_invites"][0]["id"]
        self.assertEqual(self.client.post(f"/api/pong/{gid}/accept").status_code, 404)
        self.assertEqual(b.post(f"/api/pong/{gid}/decline").status_code, 200)
        self.assertEqual(b.get("/api/state").json()["pong_invites"], [])

    def test_full_game_pays_everyone_and_winner_extra(self):
        b, mine, theirs, gid, playing = self.start()
        self.assertEqual(playing, gid)
        ra, rb = [x["ratos"] for x in self.balances(b)]
        va, vb = self.play(gid, b, self.track, self.dodge)
        self.assertEqual((va["rounds"], va["result"]["winner"], vb["result"]["winner"]), ({"me": 2, "opp": 0}, "me", "opp"))
        self.assertEqual((va["result"]["gain"], va["result"]["ratos"], vb["result"]["gain"], vb["result"]["ratos"]), (15, 10, 10, 5))
        sa, sb = self.balances(b)
        self.assertEqual((sa["ratos"], sb["ratos"]), (ra + 10, rb + 5))
        self.assertIsNone(sa["pong_game"])

    def test_draw_pays_by_rounds_and_does_not_use_up_a_game(self):
        b, mine, theirs, gid, _ = self.start()
        round_policy = lambda lazy_round: (lambda v: self.dodge(v) if v["round"] == lazy_round else self.track(v))  # noqa: E731
        va, vb = self.play(gid, b, round_policy(2), round_policy(1))
        self.assertEqual((va["result"]["winner"], va["result"]["counted"], va["result"]["gain"], va["result"]["ratos"]), ("draw", False, 3, 2))
        self.assertEqual((vb["result"]["gain"], vb["result"]["ratos"]), (3, 2))

    def test_games_after_the_free_ones_pay_only_per_round_won(self):
        pets.CFG["pong_free_games"] = 1
        b, mine, theirs, gid, _ = self.start()
        self.play(gid, b, self.track, self.dodge)
        ra, rb = [x["ratos"] for x in self.balances(b)]
        gid2, _ = self.open_game(b, mine, theirs)
        va, vb = self.play(gid2, b, self.track, self.dodge)
        self.assertEqual((va["result"]["gain"], va["result"]["ratos"], vb["result"]["gain"], vb["result"]["ratos"]), (6, 4, 0, 0))
        self.assertEqual([x["ratos"] for x in self.balances(b)], [ra + 4, rb])

    def test_leaving_gives_the_other_player_the_base_prize(self):
        b, mine, theirs, gid, _ = self.start()
        self.t += 1
        self.client.post(f"/api/pong/{gid}/move", json={"x": 0.5})
        self.t += 11
        va = self.client.post(f"/api/pong/{gid}/move", json={"x": 0.5}).json()
        self.assertEqual((va["status"], va["result"]["winner"], va["result"]["walkover"], va["result"]["gain"], va["result"]["ratos"]), ("done", "me", True, 10, 5))
        vb = b.post(f"/api/pong/{gid}/move", json={}).json()
        self.assertEqual((vb["result"]["winner"], vb["result"]["gain"], vb["result"]["ratos"]), ("opp", 0, 0))

    def test_stranger_cannot_move(self):
        b, mine, theirs, gid, _ = self.start()
        c = TestClient(self.client.app)
        c.post("/api/register", json={"email": "cris@example.com", "password": PW, "alias": "cris"})
        self.assertEqual(c.post(f"/api/pong/{gid}/move", json={"x": 0.5}).status_code, 404)


class WardrobeTest(Base):
    def buy(self, *items):
        r = self.client.post("/api/shop/checkout", json={"items": {i: 1 for i in items}})
        self.assertEqual(r.status_code, 200, r.text)

    def test_wear_and_take_off_moves_the_item_between_pantry_and_pet(self):
        pid = self.adopt(species="dog")["id"]
        self.buy("collar", "coat", "hat")
        r = self.client.post(f"/api/pets/{pid}/wear", json={"item": "collar"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["pets"][-1]["worn"], ["🦮"])
        w = self.client.get(f"/api/pets/{pid}/wardrobe").json()
        self.assertEqual(([x["key"] for x in w["worn"]], w["slows"], sorted(x["key"] for x in w["available"])), (["collar"], 2, ["coat", "hat"]))
        self.assertEqual(self.client.post(f"/api/pets/{pid}/wear", json={"item": "collar"}).status_code, 409)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/wear", json={"item": "coat"}).status_code, 200)
        third = self.client.post(f"/api/pets/{pid}/wear", json={"item": "hat"})
        self.assertEqual(third.status_code, 409)
        self.assertIn("2 accesorios", third.json()["detail"])
        r = self.client.post(f"/api/pets/{pid}/unwear", json={"item": "collar"})
        self.assertEqual(r.json()["pets"][-1]["worn"], ["🧥"])
        self.assertEqual(self.client.post(f"/api/pets/{pid}/unwear", json={"item": "collar"}).status_code, 409)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/wear", json={"item": "hat"}).status_code, 200)

    def test_only_fitting_accessories_and_only_from_the_pantry(self):
        pid = self.adopt(species="cat")["id"]
        self.assertEqual(self.client.post(f"/api/pets/{pid}/wear", json={"item": "collar"}).status_code, 409)
        self.buy("coat", "cage")
        for item in ("coat", "cage"):
            r = self.client.post(f"/api/pets/{pid}/wear", json={"item": item})
            self.assertEqual(r.status_code, 409)
            self.assertIn("no es para", r.json()["detail"])
        self.assertEqual(self.client.post(f"/api/pets/{pid}/wear", json={"item": "nope"}).status_code, 404)
        left = {x["key"]: x["fits"] for x in self.client.get(f"/api/pets/{pid}/wardrobe").json()["available"]}
        self.assertEqual(left, {"coat": False, "cage": False})

    def test_accessories_slow_down_the_loss_of_affection(self):
        a = self.adopt(species="dog", name="Rex")["id"]
        b = self.adopt(species="dog", name="Tom")["id"]
        self.buy("collar", "hat")
        self.client.post(f"/api/pets/{a}/wear", json={"item": "collar"})
        self.client.post(f"/api/pets/{a}/wear", json={"item": "hat"})
        self.advance(24)
        pets_ = {p["id"]: p for p in self.client.get("/api/state").json()["pets"]}
        self.assertEqual((pets_[b]["affection"], pets_[a]["affection"]), (54, 57))


class ManifestTest(Base):
    def test_manifest_and_icons_are_served_for_installing_the_app(self):
        r = self.client.get("/manifest.webmanifest")
        self.assertEqual(r.status_code, 200)
        m = r.json()
        self.assertEqual((m["display"], m["start_url"]), ("standalone", "/"))
        for icon in m["icons"]:
            self.assertEqual(self.client.get(icon["src"]).status_code, 200)
        self.assertEqual(self.client.get("/static/icons/icon-180.png").status_code, 200)


class QuestTest(Base):
    def finish(self, pid, found=None):
        q = self.pet(pid)["quest"]
        return self.client.post(f"/api/pets/{pid}/quest/complete", json={"place": q["place"], "found": q["qty"] if found is None else found})

    def test_a_pet_always_has_an_objective_with_a_scene_that_holds_the_items(self):
        pid = self.adopt()["id"]
        q = self.pet(pid)["quest"]
        self.assertEqual(q["status"], "active")
        self.assertIn(q["place"], ("beach", "field", "park"))
        self.assertGreaterEqual([x["k"] for x in q["scene"]].count(q["item"]), q["qty"])
        self.assertTrue(q["text"].startswith("Lleva a Misi de excursión"), q["text"])
        self.assertEqual(self.pet(pid)["quest"]["scene"], q["scene"])

    def test_completing_it_gives_affection_points_and_starts_the_wait(self):
        pets.CFG["quest_wait_min"] = 30
        pid = self.adopt()["id"]
        before = self.pet(pid)
        q = before["quest"]
        self.assertEqual(self.finish(pid, found=q["qty"] - 1).status_code, 422)
        r = self.client.post(f"/api/pets/{pid}/quest/complete", json={"place": "nowhere", "found": 9})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.finish(pid).status_code, 200)
        after = self.pet(pid)
        self.assertEqual(after["affection"], min(100, before["affection"] + pets.CFG["quest_affection"]))
        self.assertEqual(after["points"][q["floor"]], pets.CFG["quest_points"])
        self.assertEqual((after["quest"]["status"], after["quest"]["total"]), ("waiting", 1))
        self.assertAlmostEqual(after["quest"]["wait_seconds"], pets.CFG["quest_wait_min"] * 60, delta=5)
        diary = [e["text"] for e in self.client.get(f"/api/pets/{pid}/diary").json()["entries"]]
        self.assertTrue(any(t.startswith("Excursión ") and "Afecto +" in t for t in diary), diary)

    def test_nothing_can_be_done_while_waiting_and_a_new_one_comes_after(self):
        pets.CFG["quest_wait_min"] = 30
        pid = self.adopt()["id"]
        q = self.pet(pid)["quest"]
        self.finish(pid)
        r = self.client.post(f"/api/pets/{pid}/quest/complete", json={"place": q["place"], "found": 9})
        self.assertEqual(r.status_code, 409)
        self.advance((pets.CFG["quest_wait_min"] + 1) / 60)
        self.assertEqual(self.pet(pid)["quest"]["status"], "active")
        self.assertEqual(self.finish(pid).status_code, 200)
        self.assertEqual(self.pet(pid)["points"]["mind"], 2 * pets.CFG["quest_points"])

    def test_the_next_one_is_immediate_until_the_daily_limit_and_then_waits_for_tomorrow(self):
        pets.CFG["quest_daily_max"] = 2
        pid = self.adopt()["id"]
        self.assertEqual(self.finish(pid).status_code, 200)
        q = self.pet(pid)["quest"]
        self.assertEqual((q["status"], q["today"], q["daily_max"]), ("active", 1, 2))
        self.assertEqual(self.finish(pid).status_code, 200)
        q = self.pet(pid)["quest"]
        self.assertEqual((q["status"], q["today"]), ("waiting", 2))
        self.assertGreater(q["wait_seconds"], 60)
        self.assertEqual(self.client.post(f"/api/pets/{pid}/quest/complete", json={"place": q["place"], "found": 9}).status_code, 409)
        self.advance(13)
        q = self.pet(pid)["quest"]
        self.assertEqual((q["status"], q["today"]), ("active", 0))

    def test_guests_have_no_objectives(self):
        g = TestClient(create_app(self.engine, secret="x" * 32))
        self.assertEqual(g.post("/api/guest", json={"species": "cat"}).status_code, 201)
        st = g.get("/api/state").json()
        self.assertIsNone(st["pets"][0]["quest"])
        r = g.post(f"/api/pets/{st['pets'][0]['id']}/quest/complete", json={"place": "beach", "found": 3})
        self.assertEqual(r.status_code, 403)

    def test_the_texts_translate(self):
        pid = self.adopt()["id"]
        self.finish(pid)
        ca = self.client.get(f"/api/pets/{pid}/diary", headers={"X-Lang": "ca"}).json()["entries"]
        self.assertTrue(any(e["text"].startswith("Excursió ") and "Afecte +" in e["text"] for e in ca), ca)
        st = self.client.get("/api/state", headers={"X-Lang": "ca"}).json()["pets"][0]
        self.assertEqual((st["quest"]["status"], st["quest"]["today"]), ("active", 1))


class I18nTest(Base):
    def test_errors_follow_the_language_header_and_default_to_spanish(self):
        pid = self.adopt()["id"]
        self.client.post("/api/shop/checkout", json={"items": {"collar": 1}})
        r = self.client.post(f"/api/pets/{pid}/give", json={"item": "acc:collar"})
        self.assertEqual((r.status_code, "accesorio" in r.json()["detail"]), (409, True))
        for lang, word in (("ca", "accessori"), ("en", "accessory")):
            r = self.client.post(f"/api/pets/{pid}/give", json={"item": "acc:collar"}, headers={"X-Lang": lang})
            self.assertIn(word, r.json()["detail"])
        r = self.client.post(f"/api/pets/{pid}/give", json={"item": "acc:collar"}, headers={"X-Lang": "xx"})
        self.assertIn("accesorio", r.json()["detail"])

    def test_diary_and_state_are_translated_but_names_are_not(self):
        pid = self.adopt(name="Cariño")["id"]
        self.client.post(f"/api/pets/{pid}/love/pet")
        en = self.client.get(f"/api/pets/{pid}/diary", headers={"X-Lang": "en"}).json()["entries"]
        texts = [e["text"] for e in en]
        self.assertTrue(any(t.startswith("Petting: affection") for t in texts), texts)
        es = self.client.get(f"/api/pets/{pid}/diary").json()["entries"]
        self.assertTrue(any(e["text"].startswith("Caricias: afecto") for e in es))
        st = self.client.get("/api/state", headers={"X-Lang": "ca"}).json()
        self.assertEqual(st["pets"][-1]["name"], "Cariño")

    def test_rules_page_in_three_languages_with_real_values(self):
        es = self.client.get("/normas?lang=es").text
        ca = self.client.get("/normas?lang=ca").text
        en = self.client.get("/normas?lang=en").text
        self.assertIn("5 ratos + 3 por cada día entero", es)
        self.assertIn("5 estones + 3 per cada dia sencer", ca)
        self.assertIn("5 moments + 3 for each full day", en)
        self.assertIn('<html lang="ca">', ca)
        self.assertIn("Gat</b>: menjar 1", ca)
        self.assertIn("Dog</b>: eat 1, drink 1, clean 2, move 2", en)
        self.assertNotIn("{", ca.split("<main>")[1])
        self.assertIn('<html lang="es">', self.client.get("/normas?lang=xx").text)
        self.assertIn('<html lang="en">', self.client.get("/normas", headers={"Accept-Language": "en-GB"}).text)

    def test_every_dictionary_entry_translates_its_own_example(self):
        import re
        import i18n
        for es, ca, en in (e for raw in i18n.ENTRIES for e in i18n._expand(raw)):
            for lang, to in (("ca", ca), ("en", en)):
                source = es.lstrip("=")
                vals = iter(["Misi", "5", "7", "9", "11", "13", "15", "17"])
                caps = []
                def pick(m):
                    v = "Misi" if m.group(0) == "{s}" else str(5 + len(caps))
                    caps.append(v)
                    return v
                example = re.sub(r"\{[sn]\}", pick, source)
                expected = re.sub(r"\{(\d)\}", lambda m: i18n.tr(caps[int(m.group(1)) - 1], lang) if caps else "", to)
                self.assertEqual(i18n.tr(example, lang), expected, (lang, es))

    def test_the_texts_agree_in_gender_with_the_pet(self):
        he = self.adopt(name="Rex", sex="m")
        diary = self.client.get(f"/api/pets/{he['id']}/diary").json()["entries"]
        self.assertTrue(any(e["text"].startswith("Adoptado:") for e in diary), diary)
        ca = self.client.get(f"/api/pets/{he['id']}/diary", headers={"X-Lang": "ca"}).json()["entries"]
        self.assertTrue(any(e["text"].startswith("Adoptat:") for e in ca), ca)
        she = self.adopt(name="Mimi", sex="f")
        ca = self.client.get(f"/api/pets/{she['id']}/diary", headers={"X-Lang": "ca"}).json()["entries"]
        self.assertTrue(any(e["text"].startswith("Adoptada:") for e in ca), ca)

    def test_gender_marks_and_pairs(self):
        import i18n
        self.assertEqual(i18n.gender("Está {malo|mala}.", "m"), "Está malo.")
        self.assertEqual(i18n.gender("Está {malo|mala}.", "f"), "Está mala.")
        self.assertEqual(i18n.gender_pair("Son {amigos|amigas}.", "f", "f"), "Son amigas.")
        self.assertEqual(i18n.gender_pair("Son {amigos|amigas}.", "f", "m"), "Son amigos.")
        self.assertEqual(i18n.tr("Rex ya está malo: cúralo primero.", "ca"), "Rex ja està malalt: cura'l primer.")
        self.assertEqual(i18n.tr("Mimi ya está mala: cúrala primero.", "ca"), "Mimi ja està malalta: cura-la primer.")

    def test_pet_names_cannot_carry_gender_marks(self):
        r = self.client.post("/api/pets", json={"name": "Re{x|y}", "species": "cat", "age": "adulto", "sex": "m"})
        self.assertEqual(r.json()["pets"][-1]["name"], "Rexy")

    def test_the_account_remembers_the_language_and_push_text_uses_it(self):
        import i18n
        self.adopt()
        self.client.get("/api/state", headers={"X-Lang": "en"})
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT lang FROM users")).scalar(), "en")
        self.assertEqual(i18n.tr("🏓 Misi (ana) aceptó el ping-pong. ¡Entra a jugar!", "en"), "🏓 Misi (ana) accepted the ping-pong. Come and play!")
        self.assertEqual(i18n.tr("Misi: Llegó una epidemia: se libró gracias a la vacuna.", "ca"), "Misi: Va arribar una epidèmia: se'n va lliurar gràcies a la vacuna.")


if __name__ == "__main__":
    unittest.main()


def leaver_delete(client, case):
    name = client.get("/api/state").json()["pets"][0]["name"]
    assert client.post("/api/account/delete", json={"confirm": name.lower()}).status_code == 200
    token = re.search(r"#delete=([\w-]+)", case.sent[-1][2]).group(1)
    return client.post("/api/account/delete/confirm", json={"token": token})


class VerifyResetTest(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.c = TestClient(create_app(self.engine, secret="v" * 32, mailer=lambda to, subject, body: self.sent.append((to, subject, body)), require_verify=True))
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM auth_tokens"))

    def token(self, n=-1):
        return re.search(r"#(?:verify|reset|delete)=([\w-]+)", self.sent[n][2]).group(1)

    def test_register_sends_mail_and_blocks_play_until_verified(self):
        self.assertEqual(self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"}, headers={"x-lang": "ca"}).status_code, 201)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0][0], "nuevo@example.com")
        self.assertIn("Confirma el teu correu", self.sent[0][1])
        self.assertTrue(self.c.get("/api/state").json()["unverified"])
        self.assertEqual(self.c.post("/api/pay").status_code, 403)
        self.assertEqual(self.c.post("/api/verify", json={"token": "nope"}).status_code, 400)
        self.assertEqual(self.c.post("/api/verify", json={"token": self.token()}).status_code, 200)
        self.assertNotIn("unverified", self.c.get("/api/state").json())
        self.assertEqual(self.c.post("/api/verify", json={"token": self.token()}).status_code, 400)

    def test_resend_is_throttled_and_old_link_dies_with_use(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        self.assertEqual(self.c.post("/api/resend-verification").status_code, 429)
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE auth_tokens SET created_at = created_at - INTERVAL 5 MINUTE"))
        self.assertEqual(self.c.post("/api/resend-verification").status_code, 200)
        self.assertEqual(len(self.sent), 2)

    def test_expired_verify_link_is_rejected(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE auth_tokens SET expires_at = expires_at - INTERVAL 2 DAY"))
        self.assertEqual(self.c.post("/api/verify", json={"token": self.token()}).status_code, 400)

    def test_forgot_reset_flow(self):
        new_pw = secrets.token_urlsafe(16)
        self.assertEqual(self.c.post("/api/forgot", json={"email": "nadie@example.com"}).json(), {"ok": True})
        self.assertEqual(self.sent, [])
        self.assertEqual(self.c.post("/api/forgot", json={"email": "ANA@example.com"}, headers={"x-lang": "en"}).json(), {"ok": True})
        self.assertEqual(len(self.sent), 1)
        self.assertIn("Recover your password", self.sent[0][1])
        self.assertEqual(self.c.post("/api/reset", json={"token": self.token(), "password": "corta"}).status_code, 422)
        self.assertEqual(self.c.post("/api/reset", json={"token": self.token(), "password": new_pw}).status_code, 200)
        self.assertEqual(self.c.post("/api/reset", json={"token": self.token(), "password": new_pw}).status_code, 400)
        self.assertEqual(self.c.post("/api/login", json={"email": "ana@example.com", "password": PW, "alias": ""}).status_code, 401)
        self.assertEqual(self.c.post("/api/login", json={"email": "ana@example.com", "password": new_pw, "alias": ""}).status_code, 200)

    def test_reset_also_verifies_and_forgot_is_throttled(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        self.c.post("/api/forgot", json={"email": "nuevo@example.com"})
        self.assertEqual(len(self.sent), 2)
        self.c.post("/api/forgot", json={"email": "nuevo@example.com"})
        self.assertEqual(len(self.sent), 2)
        self.c.post("/api/reset", json={"token": self.token(), "password": secrets.token_urlsafe(12)})
        with self.engine.connect() as conn:
            self.assertIsNotNone(conn.execute(text("SELECT email_verified_at FROM users WHERE email = 'nuevo@example.com'")).scalar())

    def test_delete_account_needs_typed_confirmation_then_mail_link(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        self.c.post("/api/verify", json={"token": self.token()})
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": "12a4"}).status_code, 422)
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": "1234"}).status_code, 200)
        self.assertIn("borrar tu cuenta", self.sent[-1][1])
        self.assertEqual(self.c.get("/api/state").status_code, 200)
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": "1234"}).status_code, 429)
        self.assertEqual(self.c.post("/api/account/delete/confirm", json={"token": "nope"}).status_code, 400)
        self.assertEqual(self.c.post("/api/account/delete/confirm", json={"token": self.token()}).status_code, 200)
        self.assertEqual(self.c.get("/api/state").status_code, 401)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT COUNT(*) FROM users WHERE email = 'nuevo@example.com'")).scalar(), 0)
            self.assertEqual(conn.execute(text("SELECT COUNT(*) FROM auth_tokens")).scalar(), 0)

    def test_delete_with_pets_needs_a_pet_name(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        self.c.post("/api/verify", json={"token": self.token()})
        self.c.post("/api/pets", json={"name": "Nube", "species": "cat", "sex": "f", "age": "adulto"})
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": "1234"}).status_code, 422)
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": "otra"}).status_code, 422)
        self.assertEqual(self.c.post("/api/account/delete", json={"confirm": " nube "}).status_code, 200)

    def test_delete_link_expires_and_verify_link_cannot_delete(self):
        self.c.post("/api/register", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        verify_token = self.token()
        self.assertEqual(self.c.post("/api/account/delete/confirm", json={"token": verify_token}).status_code, 400)
        self.c.post("/api/verify", json={"token": verify_token})
        self.c.post("/api/account/delete", json={"confirm": "1234"})
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE auth_tokens SET expires_at = expires_at - INTERVAL 2 DAY"))
        self.assertEqual(self.c.post("/api/account/delete/confirm", json={"token": self.token()}).status_code, 400)

    def test_admin_cannot_delete_account(self):
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE users SET is_admin = 1 WHERE email = 'ana@example.com'"))
        a = TestClient(create_app(self.engine, secret="a" * 32, require_verify=False))
        a.post("/api/login", json={"email": "ana@example.com", "password": PW, "alias": ""})
        self.assertEqual(a.post("/api/account/delete", json={"confirm": "1234"}).status_code, 403)

    def test_leaving_sends_pets_to_shelter_and_others_can_adopt(self):
        leaver = TestClient(create_app(self.engine, secret="l" * 32, require_verify=False, mailer=lambda to, subject, body: self.sent.append((to, subject, body))))
        leaver.post("/api/register", json={"email": "sale@example.com", "password": PW, "alias": "sale"})
        self.assertEqual(leaver.post("/api/pets", json={"name": "Nube", "species": "cat", "sex": "f", "age": "adulto"}).status_code, 201)
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE pets SET chip_at = NOW(), accessories = 'collar' WHERE name = 'Nube'"))
        self.assertEqual(self.c.get("/api/shelter").status_code, 401)
        self.assertEqual(leaver_delete(leaver, self).status_code, 200)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT COUNT(*) FROM users WHERE email = 'sale@example.com'")).scalar(), 0)
            row = conn.execute(text("SELECT p.name, p.accessories, p.state, u.is_system, u.email FROM pets p JOIN users u ON u.id = p.user_id WHERE p.name = 'Nube'")).first()
        self.assertEqual((row[0], row[1], row[2], row[3]), ("Nube", None, "ok", 1))
        self.assertNotIn("sale", row[4])
        ana = TestClient(create_app(self.engine, secret="x" * 32, require_verify=False))
        ana.post("/api/login", json={"email": "ana@example.com", "password": PW, "alias": ""})
        listed = ana.get("/api/shelter").json()["pets"]
        self.assertEqual([p["name"] for p in listed], ["Nube"])
        self.assertEqual(ana.post("/api/shelter/9999/adopt", json={}).status_code, 404)
        r = ana.post(f"/api/shelter/{listed[0]['id']}/adopt", json={"name": "Copo"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([p["name"] for p in r.json()["pets"]], ["Copo"])
        self.assertEqual(ana.get("/api/shelter").json()["pets"], [])
        self.assertEqual(ana.post(f"/api/shelter/{listed[0]['id']}/adopt", json={}).status_code, 404)

    def test_shelter_adoption_respects_limits_and_plaza_hides_shelter(self):
        self.client.post("/api/pets", json={"name": "Joven", "species": "dog", "sex": "m", "age": "joven"})
        leaver = TestClient(create_app(self.engine, secret="l" * 32, require_verify=False, mailer=lambda to, subject, body: self.sent.append((to, subject, body))))
        leaver.post("/api/register", json={"email": "sale@example.com", "password": PW, "alias": "sale"})
        leaver.post("/api/pets", json={"name": "Nube", "species": "cat", "sex": "f", "age": "adulto"})
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE pets SET chip_at = NOW() WHERE name = 'Nube'"))
        leaver_delete(leaver, self)
        pid = self.client.get("/api/shelter").json()["pets"][0]["id"]
        self.assertEqual(self.client.post(f"/api/shelter/{pid}/adopt", json={}).status_code, 409)
        mine = self.client.get("/api/state").json()["pets"][0]["id"]
        self.assertEqual([e["name"] for e in self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"]], [])


class VersionTest(Base):
    def test_page_carries_version_and_is_not_cached(self):
        import re as _re
        r = self.client.get("/")
        self.assertEqual(r.headers["cache-control"], "no-store")
        build = self.client.get("/api/version").json()["version"]
        self.assertTrue(_re.fullmatch(r"\d{4}\.\d{2}\.\d{2}-\d{4}", build))
        self.assertIn(f"const BUILD = '{build}'", r.text)
        self.assertEqual(self.client.get("/api/state").json()["version"], build)
        self.assertEqual(self.client.get("/static/i18n.js").headers["cache-control"], "no-cache")


class ResidentsTest(PlazaBase):
    def setUp(self):
        super().setUp()
        self.client = TestClient(create_app(self.engine, secret="x" * 32, seed_residents=True))
        self.client.post("/api/login", json={"email": "ana@example.com", "password": PW, "alias": ""})

    def residents_in(self, plaza):
        return [e for e in plaza if e["owner"] == "Vecindario"]

    def test_created_once_and_visible_in_plaza_with_varied_moods(self):
        create_app(self.engine, secret="z" * 32, seed_residents=True)
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("SELECT COUNT(*) FROM pets p JOIN users u ON u.id = p.user_id WHERE u.alias = 'Vecindario'")).scalar(), 12)
        mine = self.chipped_pet(self.client, "Misi")
        seen = self.residents_in(self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"])
        self.assertEqual(len(seen), 12)
        self.assertEqual({e["mood"] for e in seen}, {"😊", "🥺", "🤒"})

    def test_friendship_is_instant_limited_and_they_never_change(self):
        mine = self.chipped_pet(self.client, "Misi")
        plaza = self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"]
        resident = next(e for e in plaza if e["name"] == "Misi" and e["owner"] == "Vecindario")
        r = self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": resident["id"]})
        self.assertEqual((r.status_code, r.json()["result"]), (200, "accepted"))
        friend = self.client.get(f"/api/pets/{mine}/plaza").json()["friends"][0]
        self.assertEqual(friend["name"], "Misi")
        self.assertIn("Vecindario", friend["meet"]["virtual"])
        self.assertIn("Vecindario", friend["meet"]["online"])
        self.advance(24 * 30)
        after = self.client.get(f"/api/pets/{mine}/plaza").json()
        self.assertEqual({e["mood"] for e in self.residents_in(after["plaza"] + after["friends"])}, {"😊", "🥺", "🤒"})

    def test_two_friendships_per_player_then_busy(self):
        mine = self.chipped_pet(self.client, "Misi")
        resident = next(e for e in self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"] if e["name"] == "Tom")
        with self.engine.begin() as conn:
            uid = conn.execute(text("SELECT id FROM users WHERE email = 'ana@example.com'")).scalar()
            for n in ("X1", "X2"):
                conn.execute(text("INSERT INTO pets (user_id, name, species, sex, born_at, state, state_since, ladder_reset_at, baseline_at, outbreak_seen) VALUES (:u, :n, 'cat', 'f', NOW(), 'ok', NOW(), NOW(), NOW(), 0)"), {"u": uid, "n": n})
                pid = conn.execute(text("SELECT id FROM pets WHERE name = :n"), {"n": n}).scalar()
                conn.execute(text("INSERT INTO invitations (from_pet_id, to_pet_id, status, created_at) VALUES (:a, :b, 'accepted', NOW())"), {"a": pid, "b": resident["id"]})
        r = self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": resident["id"]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("mucha gente", r.json()["detail"])

    def test_resident_cannot_play_pong(self):
        mine = self.chipped_pet(self.client, "Misi")
        resident = next(e for e in self.client.get(f"/api/pets/{mine}/plaza").json()["plaza"] if e["name"] == "Fido")
        self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": resident["id"]})
        r = self.client.post(f"/api/pets/{mine}/pong", json={"to": resident["id"]})
        self.assertEqual(r.status_code, 409)
        self.assertIn("Vecindario", r.json()["detail"])

    def test_stage_codes_are_not_translated_for_catalan_and_english_players(self):
        mine = self.chipped_pet(self.client, "Misi")
        for lang in ("ca", "en"):
            h = {"x-lang": lang}
            entries = self.client.get(f"/api/pets/{mine}/plaza", headers=h).json()["plaza"]
            self.assertEqual({e["stage"] for e in entries}, {"adulto"})
            self.assertEqual(self.client.get("/api/state", headers=h).json()["pets"][0]["stage"], "adulto")


class ActivityTest(Base):
    def rows(self, where="1=1"):
        with self.engine.connect() as conn:
            return conn.execute(text(f"SELECT a.kind, a.tag, a.is_action, a.ratos_in, a.ratos_out, u.alias FROM activity_log a LEFT JOIN users u ON u.id = a.user_id WHERE {where} ORDER BY a.id")).all()

    def test_actions_and_ratos_are_recorded_but_logins_and_reads_are_not(self):
        pid = self.adopt()["id"]
        self.client.get("/api/state")
        self.client.post("/api/logout")
        self.client.post("/api/login", json={"email": "ana@example.com", "password": PW, "alias": ""})
        rows = self.rows()
        self.assertEqual([r[0] for r in rows], ["pets"])
        self.assertEqual((rows[0][2], rows[0][3], rows[0][4]), (1, pets.CFG["pay_weekly"], 0))
        self.client.post("/api/shop/checkout", json={"items": {"chip": 1}})
        spend = self.rows("a.kind = 'shop/checkout'")
        self.assertEqual((len(spend), spend[0][3], spend[0][4]), (1, 0, pets.CFG["price_chip"]))
        self.assertEqual(self.client.post("/api/pets/9999/act/food").status_code, 404)
        self.assertEqual(len(self.rows("a.kind LIKE 'pets/%/act/%'")), 0)

    def test_excess_is_tagged(self):
        pid = self.adopt()["id"]
        self.stock_up()
        for _ in range(8):
            if self.client.post(f"/api/pets/{pid}/act/food").json().get("excess"):
                break
        tagged = self.rows("a.tag = 'excess'")
        self.assertEqual(len(tagged), 1)
        self.assertGreater(len(self.rows("a.kind LIKE 'pets/%/act/%' AND a.tag IS NULL")), 0)

    def test_admin_report_is_admin_only_and_keeps_deleted_accounts_anonymous(self):
        self.assertEqual(self.client.get("/api/admin/activity").status_code, 403)
        self.adopt()
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE users SET is_admin = 1 WHERE email = 'ana@example.com'"))
        data = self.client.get("/api/admin/activity").json()
        self.assertEqual(data["users"][0]["alias"], "ana")
        self.assertEqual((data["users"][0]["actions"], data["users"][0]["active_days"]), (1, 1))
        self.assertEqual(data["totals"]["ratos_in"], pets.CFG["pay_weekly"])
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM users WHERE email = 'ana@example.com'"))
        self.assertEqual(len(self.rows("a.user_id IS NULL")), 1)


class ActivityMeetingTest(MeetingTest):
    def test_ratos_received_by_the_other_player_are_logged_without_counting_as_action(self):
        b, mine, theirs = self.friends()
        b.get("/api/state")
        self.client.get("/api/state")
        self.client.post(f"/api/pets/{mine}/meet/online", json={"to": theirs})
        meeting = b.get("/api/state").json()["meet_invites"][0]["id"]
        self.assertEqual(b.post(f"/api/meetings/{meeting}/accept").status_code, 200)
        with self.engine.connect() as conn:
            rows = conn.execute(text("SELECT u.alias, a.is_action, a.tag, a.ratos_in FROM activity_log a JOIN users u ON u.id = a.user_id WHERE a.kind LIKE 'meetings/%' ORDER BY a.id")).all()
        self.assertEqual([(r[0], r[1], r[2], r[3]) for r in rows], [("bea", 1, None, 10), ("ana", 0, "received", 10)])


class UsageTest(Base):
    def row(self):
        with self.engine.connect() as conn:
            return conn.execute(text("SELECT visible_s, sessions, longest_s, warned FROM usage_day u JOIN users x ON x.id = u.user_id WHERE x.email = 'ana@example.com'")).one()

    def back(self, seconds):
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE usage_day SET last_at = last_at - INTERVAL :s SECOND"), {"s": seconds})

    def test_time_in_view_and_connections_are_counted_from_the_gaps(self):
        self.client.get("/api/state")
        self.assertEqual(tuple(self.row())[:2], (0, 1))
        self.back(15)
        self.client.get("/api/state")
        self.assertEqual(tuple(self.row())[:2], (15, 1))
        self.back(100)
        self.client.get("/api/state")
        self.assertEqual(tuple(self.row())[:2], (45, 1))
        self.back(40 * 60)
        self.client.get("/api/state")
        visible, sessions, longest, _ = self.row()
        self.assertEqual((visible, sessions, longest), (45, 2, 45))
        self.client.get("/api/state")
        self.assertEqual(self.row()[0], 45)

    def test_soft_notice_appears_once_and_can_be_dismissed(self):
        pets.CFG["usage_notice_min"] = 1
        self.assertFalse(self.client.get("/api/state").json()["usage_notice"])
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE usage_day SET visible_s = 60"))
        self.assertTrue(self.client.get("/api/state").json()["usage_notice"])
        self.assertEqual(self.client.post("/api/usage/ack").status_code, 200)
        self.assertFalse(self.client.get("/api/state").json()["usage_notice"])
        pets.CFG["usage_notice_min"] = 0
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE usage_day SET warned = 0, visible_s = 99999"))
        self.assertFalse(self.client.get("/api/state").json()["usage_notice"])

    def test_admin_table_flags_days_in_a_row_over_the_limit(self):
        self.assertEqual(self.client.get("/api/admin/usage").status_code, 403)
        pets.CFG.update({"usage_alert_min": 1, "usage_alert_days": 2})
        with self.engine.begin() as conn:
            conn.execute(text("UPDATE users SET is_admin = 1"))
            uid = conn.execute(text("SELECT id FROM users")).scalar()
            conn.execute(text("UPDATE usage_day SET visible_s = 120"))
            conn.execute(text("INSERT INTO usage_day (user_id, day, visible_s, sessions, first_at, last_at, longest_s, cur_visible_s, warned) VALUES (:u, CURDATE() - INTERVAL 1 DAY, 300, 2, NOW(), NOW(), 200, 0, 0)"), {"u": uid})
        row = self.client.get("/api/admin/usage").json()["users"][0]
        self.assertEqual((row["alias"], row["today_min"], row["streak"], row["flag"]), ("ana", 2, 2, True))
        self.assertGreater(row["avg7_min"], 0)


class RulesFileTest(Base):
    def test_reglas_md_is_generated_from_the_rules_page(self):
        import rules
        from pathlib import Path

        on_disk = (Path(__file__).parent / "REGLAS.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(on_disk, rules.markdown("es"), "REGLAS.md está desfasado: ejecuta `python rules.py`")
        self.assertNotIn("{", on_disk)

    def test_new_sections_are_in_the_three_languages(self):
        for lang, words in (("es", ("Vecindario", "Tu cuenta", "Lugares")), ("ca", ("Veïnat", "El teu compte", "Llocs")), ("en", ("Neighbourhood", "Your account", "Places"))):
            page = self.client.get(f"/normas?lang={lang}").text
            for word in words:
                self.assertIn(word, page, (lang, word))
            self.assertNotIn("{residents_max}", page)


class ShareTest(Base):
    def test_shared_link_preview_follows_the_lang_param(self):
        ca = self.client.get("/?amigo=CUID-X&lang=ca").text
        self.assertIn('<meta property="og:title" content="Mascotas: joc gratuït per cuidar la teva mascota virtual">', ca)
        self.assertIn("Cuidar també es juga.", ca)
        self.assertIn('<html lang="ca">', ca)
        self.assertIn("joc gratuït", self.client.get("/?amic=CUID-X").text)
        self.assertIn("free game", self.client.get("/?friend=CUID-X").text)
        self.assertIn("juego gratis", self.client.get("/?amigo=CUID-X").text)
        en = self.client.get("/?lang=en").text
        self.assertIn('<meta property="og:title" content="Mascotas: free game to look after your virtual pet">', en)
        for odd in ("", "?lang=xx", "?lang=es"):
            self.assertIn("juego gratis", self.client.get("/" + odd).text)

    def test_page_has_a_preview_for_shared_links_and_a_share_button(self):
        page = self.client.get("/").text
        self.assertIn('<meta property="og:title" content="Mascotas: juego gratis para cuidar tu mascota virtual">', page)
        self.assertRegex(page, r'<meta property="og:image" content="https?://[^"]+/static/og\.png">')
        self.assertNotIn("__BASE__", page)
        self.assertIn("menuShare", page)
        self.assertEqual(self.client.get("/static/icons/icon-512.png").status_code, 200)


class InviteTest(Base):
    def friend(self, code: str, email="amigo@example.com", alias="amigo"):
        friend = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24)))
        r = friend.post("/api/register", json={"email": email, "password": PW, "alias": alias, "invite": code})
        return friend, r

    def code(self) -> str:
        return self.client.get("/api/state").json()["invite"]["code"]

    def give_care(self, client, email: str, days: int):
        """The friend adopts a pet and has cared for it on `days` different days."""
        with self.engine.begin() as c:
            c.execute(text("UPDATE pets SET licensed_at = :n WHERE licensed_at IS NULL"), {"n": self.gnow()})
        r = client.post("/api/pets", json={"name": "Lua", "species": "cat", "age": "adulto", "sex": "f"})
        self.assertEqual(r.status_code, 201)
        pid = r.json()["pets"][-1]["id"]
        with self.engine.begin() as c:
            for d in range(days):
                c.execute(text("INSERT INTO acts (pet_id, need, at, excess) VALUES (:p, 'food', :a, 0)"), {"p": pid, "a": self.gnow() - timedelta(days=d)})

    def ratos(self, client) -> int:
        return client.get("/api/state").json()["ratos"]

    def test_everyone_gets_a_personal_code_and_a_wrong_code_is_refused(self):
        code = self.code()
        self.assertRegex(code, r"^ANA-[A-Z0-9]{3}$")
        self.assertEqual(self.code(), code)
        _, r = self.friend("NOPE-123")
        self.assertEqual(r.status_code, 422)
        _, r = self.friend(code.lower())
        self.assertEqual(r.status_code, 201)

    def test_both_win_when_the_friend_has_cared_for_enough_days(self):
        code = self.code()
        mine = self.ratos(self.client)
        friend, _ = self.friend(code)
        self.give_care(friend, "amigo@example.com", 2)
        before = self.ratos(friend)
        friend.get("/api/state")
        self.assertEqual(self.ratos(friend), before)
        self.assertEqual(self.ratos(self.client), mine)
        with self.engine.begin() as c:
            c.execute(text("INSERT INTO acts (pet_id, need, at, excess) SELECT id, 'food', :a, 0 FROM pets WHERE name = 'Lua'"), {"a": self.gnow() - timedelta(days=5)})
        friend.get("/api/state")
        reward = pets.CFG["invite_reward"]
        self.assertEqual(self.ratos(friend), before + reward)
        self.assertEqual(self.ratos(self.client), mine + reward)
        self.assertEqual(self.client.get("/api/state").json()["invite"]["rewarded"], 1)
        friend.get("/api/state")
        self.assertEqual(self.ratos(friend), before + reward)
        notes = self.client.get("/api/notifications").json()
        self.assertTrue(any("amigo" in n["text"] and "ratos" in n["text"] for n in notes["items"]))

    def test_a_player_without_inviter_never_gets_the_prize(self):
        self.give_care(self.client, "ana@example.com", 5)
        before = self.ratos(self.client)
        self.client.get("/api/state")
        self.assertEqual(self.ratos(self.client), before)

    def test_the_cap_stops_the_inviter_but_the_friend_still_wins(self):
        pets.CFG["invite_cap"] = 1
        code = self.code()
        mine = self.ratos(self.client)
        first, _ = self.friend(code, "uno@example.com", "uno")
        second, _ = self.friend(code, "dos@example.com", "dos")
        for f, mail in ((first, "uno@example.com"), (second, "dos@example.com")):
            self.give_care(f, mail, 3)
            with self.engine.connect() as c:
                b = c.execute(text("SELECT ratos FROM users WHERE email = :m"), {"m": mail}).scalar()
            self.assertEqual(self.ratos(f), b + pets.CFG["invite_reward"])
        self.assertEqual(self.ratos(self.client), mine + pets.CFG["invite_reward"])


class GuideTest(Base):
    def guide(self):
        return self.client.get("/api/state").json()["guide"]

    def test_steps_follow_what_the_player_does(self):
        self.assertEqual(self.guide(), {"step": 1, "of": 8, "closed": False})
        pid = self.adopt()["id"]
        self.assertEqual(self.guide()["step"], 2)
        self.assertEqual(self.client.post("/api/shop/checkout", json={"items": {"food_cat": 1}}).status_code, 200)
        self.assertEqual(self.guide()["step"], 3)
        for need in ("food", "water", "clean"):
            self.act(pid, need)
        self.assertEqual(self.guide()["step"], 3)
        self.act(pid, "move")
        self.assertEqual(self.guide()["step"], 4)

    def test_it_can_be_closed_and_reopened_and_it_expires(self):
        self.assertTrue(self.client.post("/api/guide/close").json()["guide"]["closed"])
        self.assertFalse(self.client.post("/api/guide/open").json()["guide"]["closed"])
        self.assertEqual(self.client.post("/api/guide/other").status_code, 404)
        self.advance(24 * 15)
        self.assertIsNone(self.guide())


class AdoptReminderTest(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = :n, last_seen_at = NULL, created_at = :n"), {"n": self.gnow()})

    def scan(self) -> int:
        import reminders
        from sqlalchemy.orm import Session

        with Session(self.engine) as s:
            return reminders.scan_adopt(s, self.gnow(), datetime.now(timezone.utc).replace(tzinfo=None), lambda *a: self.sent.append(a), "https://x.test")

    def test_two_emails_at_most_to_someone_without_a_pet(self):
        self.assertEqual(self.scan(), 0)
        self.advance(25)
        self.assertEqual(self.scan(), 1)
        self.assertEqual(self.scan(), 0)
        self.assertEqual(self.sent[0][0], "ana@example.com")
        self.assertIn("https://x.test/", self.sent[0][2])
        self.advance(24 * 2)
        self.assertEqual(self.scan(), 0)
        self.advance(24 * 2)
        self.assertEqual(self.scan(), 1)
        self.advance(24 * 3)
        self.assertEqual(self.scan(), 0)

    def test_not_when_there_is_a_pet_or_opted_out_or_unverified_or_old(self):
        self.advance(25)
        self.client.post("/api/account/reminders", json={"on": False})
        self.assertEqual(self.scan(), 0)
        self.client.post("/api/account/reminders", json={"on": True})
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = NULL"))
        self.assertEqual(self.scan(), 0)
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = :n"), {"n": self.gnow()})
        self.adopt()
        self.assertEqual(self.scan(), 0)

    def test_an_old_account_is_left_alone(self):
        self.advance(24 * 15)
        self.assertEqual(self.scan(), 0)


class GuestTest(Base):
    def new_guest(self, species="cat", name="", lang=None):
        app = create_app(self.engine, secret=secrets.token_urlsafe(24))
        guest = TestClient(app)
        headers = {"x-lang": lang} if lang else {}
        r = guest.post("/api/guest", json={"species": species, "name": name}, headers=headers)
        return guest, r

    def test_a_guest_starts_with_one_pet_and_the_basic_ratos(self):
        guest, r = self.new_guest("dog")
        self.assertEqual(r.status_code, 201)
        state = guest.get("/api/state").json()
        self.assertTrue(state["guest"])
        self.assertIsNone(state["invite"])
        self.assertEqual(state["ratos"], pets.CFG["start_ratos"] + pets.CFG["pay_weekly"])
        self.assertEqual([(p["species"], p["name"], p["stage"]) for p in state["pets"]], [("dog", "Mi perro", "adulto")])
        self.assertEqual(guest.post("/api/pets", json={"name": "Otra", "species": "cat"}).status_code, 409)
        _, r = self.new_guest("dragon")
        self.assertEqual(r.status_code, 422)
        g2, _ = self.new_guest("rabbit", "Nube")
        self.assertEqual(g2.get("/api/state").json()["pets"][0]["name"], "Nube")
        g3, _ = self.new_guest("cat", lang="ca")
        self.assertEqual(g3.get("/api/state").json()["pets"][0]["name"], "El meu gat")

    def test_basic_care_and_the_basic_shop_work(self):
        guest, _ = self.new_guest()
        pid = guest.get("/api/state").json()["pets"][0]["id"]
        self.assertEqual(guest.post("/api/shop/checkout", json={"items": {"food_cat": 1, "water": 1}}).status_code, 200)
        self.assertEqual(guest.post(f"/api/pets/{pid}/act/water").status_code, 200)
        aisles = [a["key"] for a in guest.get("/api/shop").json()["aisles"]]
        self.assertNotIn("services", aisles)
        self.assertNotIn("acc", aisles)
        self.assertIn("food", aisles)
        self.assertEqual(guest.post("/api/shop/checkout", json={"items": {"groom": 1}}).status_code, 403)

    def test_the_social_and_premium_places_are_locked(self):
        guest, _ = self.new_guest()
        pid = guest.get("/api/state").json()["pets"][0]["id"]
        for method, url, body in (
            ("get", f"/api/pets/{pid}/plaza", None), ("post", f"/api/pets/{pid}/plaza/invite", {"to": 1}),
            ("post", f"/api/pets/{pid}/clinic/chip", None), ("post", f"/api/pets/{pid}/groom", None),
            ("post", f"/api/pets/{pid}/holiday", {"days": 1}), ("get", f"/api/pets/{pid}/wardrobe", None),
            ("post", f"/api/pets/{pid}/school/start", {"order": "sit"}), ("post", "/api/account/reminders", {"on": False}),
        ):
            r = guest.request(method, url, json=body) if body is not None else guest.request(method, url)
            self.assertEqual(r.status_code, 403, url)
            self.assertIn("invitado", r.json()["detail"].lower())

    def test_at_most_five_guests_a_day_from_the_same_place(self):
        import ratelimit
        ratelimit.clear()
        os.environ["MASCOTAS2_RATELIMIT"] = "1"
        self.addCleanup(lambda: os.environ.__setitem__("MASCOTAS2_RATELIMIT", "0"))
        self.addCleanup(ratelimit.clear)
        app = create_app(self.engine, secret=secrets.token_urlsafe(24))
        c = TestClient(app)
        codes = [c.post("/api/guest", json={"species": "cat"}).status_code for _ in range(6)]
        self.assertEqual(codes, [201] * 5 + [429])

    def test_registering_keeps_the_pet_and_unlocks_everything(self):
        guest, _ = self.new_guest("rabbit", "Nube")
        before = guest.get("/api/state").json()
        r = guest.post("/api/guest/upgrade", json={"email": "nuevo@example.com", "password": PW, "alias": "nuevo"})
        self.assertEqual(r.status_code, 200)
        after = guest.get("/api/state").json()
        self.assertFalse(after["guest"])
        self.assertEqual([p["name"] for p in after["pets"]], ["Nube"])
        self.assertEqual(after["ratos"], before["ratos"])
        self.assertEqual(after["alias"], "nuevo")
        pid = after["pets"][0]["id"]
        self.assertNotEqual(guest.get(f"/api/pets/{pid}/plaza").status_code, 403)
        self.assertEqual(guest.post("/api/guest/upgrade", json={"email": "otro@example.com", "password": PW, "alias": "otro"}).status_code, 409)
        other = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24)))
        self.assertEqual(other.post("/api/login", json={"email": "nuevo@example.com", "password": PW}).status_code, 200)

    def test_upgrade_checks_the_form_and_the_email(self):
        guest, _ = self.new_guest()
        self.assertEqual(guest.post("/api/guest/upgrade", json={"email": "mal", "password": PW, "alias": "ok1"}).status_code, 422)
        self.assertEqual(guest.post("/api/guest/upgrade", json={"email": "ana@example.com", "password": PW, "alias": "ana2"}).status_code, 409)
        self.assertTrue(guest.get("/api/state").json()["guest"])

    def test_activity_older_than_90_days_is_purged(self):
        import reminders
        from sqlalchemy.orm import Session

        self.client.get("/api/state")
        with self.engine.begin() as c:
            c.execute(text("INSERT INTO activity_log (user_id, at, kind, is_action, ratos_in, ratos_out) VALUES (NULL, :a, 'old', 1, 0, 0), (NULL, :b, 'new', 1, 0, 0)"),
                      {"a": self.gnow() - timedelta(days=91), "b": self.gnow() - timedelta(days=89)})
        with Session(self.engine) as s:
            self.assertEqual(reminders.purge_activity(s, self.gnow()), 1)
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM activity_log WHERE kind = 'old'")).scalar(), 0)
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM activity_log WHERE kind = 'new'")).scalar(), 1)

    def test_idle_guests_are_deleted_with_their_pet(self):
        import reminders
        from sqlalchemy.orm import Session

        guest, _ = self.new_guest()
        with Session(self.engine) as s:
            self.assertEqual(reminders.purge_guests(s, self.gnow() + timedelta(days=13)), 0)
            self.assertEqual(reminders.purge_guests(s, self.gnow() + timedelta(days=15)), 1)
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM users WHERE is_guest = 1")).scalar(), 0)
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM pets WHERE user_id NOT IN (SELECT id FROM users)")).scalar(), 0)
        self.assertEqual(self.client.get("/api/state").status_code, 200)

    def test_a_guest_plays_even_when_the_server_asks_for_verified_emails(self):
        strict = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24), require_verify=True, mailer=lambda *a: None))
        self.assertEqual(strict.post("/api/guest", json={"species": "cat"}).status_code, 201)
        state = strict.get("/api/state").json()
        self.assertTrue(state["guest"])
        pid = state["pets"][0]["id"]
        self.assertEqual(strict.post("/api/shop/checkout", json={"items": {"food_cat": 1, "water": 1}}).status_code, 200)
        self.assertEqual(strict.post(f"/api/pets/{pid}/act/food").status_code, 200)
        self.assertEqual(strict.post("/api/guest/upgrade", json={"email": "estricto@example.com", "password": PW, "alias": "estricto"}).status_code, 200)
        self.assertTrue(strict.get("/api/state").json()["unverified"])


class PrivacyTest(Base):
    def test_the_privacy_page_exists_in_three_languages(self):
        for lang, word in (("es", "Qué datos guardamos"), ("ca", "Quines dades guardem"), ("en", "What data we keep")):
            r = self.client.get(f"/privacidad?lang={lang}")
            self.assertEqual(r.status_code, 200)
            self.assertIn(word, r.text)
            self.assertIn("hartachoorg@gmail.com", r.text)
            self.assertNotIn("{contact}", r.text)
        self.assertEqual(self.client.get("/privacitat?lang=ca").status_code, 200)

    def test_the_game_links_to_it(self):
        page = self.client.get("/").text
        self.assertIn("welcomePrivacy", page)
        self.assertIn("/privacidad?lang=", page)


class ChatTest(PlazaBase):
    def setUp(self):
        super().setUp()
        import achievements
        import chat as chat_mod

        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = NOW()"))
        for target in (patch.object(achievements, "_home_days", return_value=10), patch.object(chat_mod, "MIN_GAP", timedelta(0))):
            target.start()
            self.addCleanup(target.stop)
        self.b = self.other_player()
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = NOW()"))
        self.mine = self.chipped_pet(self.client, "Misi")
        self.theirs = self.chipped_pet(self.b, "Luna")
        self.client.post(f"/api/pets/{self.mine}/plaza/invite", json={"to": self.theirs})
        self.assertEqual(self.b.post(f"/api/pets/{self.theirs}/plaza/invite", json={"to": self.mine}).json()["result"], "accepted")

    def write(self, client, pet, to, body):
        return client.post(f"/api/pets/{pet}/chat/text", json={"to": to, "body": body})

    def thread(self, client, pet, friend, **kw):
        return client.get(f"/api/pets/{pet}/chat/{friend}", **kw).json()

    def test_message_arrives_with_emoji_untranslated_and_bell_notice_without_text(self):
        before = self.b.get("/api/state").json()["unread"]
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "  Hola   Luna, ¿jugamos? 👍😮‍💨  ").status_code, 200)
        for lang in ("es", "ca", "en"):
            got = self.thread(self.b, self.theirs, self.mine, headers={"x-lang": lang})["messages"]
            self.assertEqual(got[-1]["body"], "Hola Luna, ¿jugamos? 👍😮‍💨")
        self.assertEqual(self.b.get("/api/state").json()["unread"], before + 1)
        bell = self.b.get("/api/notifications").json()["items"][0]["text"]
        self.assertEqual(bell, "💬 Misi (ana) ha escrito a Luna.")
        self.assertNotIn("jugamos", bell)
        self.b.get("/api/state", headers={"x-lang": "ca"})
        self.assertEqual(self.b.get("/api/notifications", headers={"x-lang": "ca"}).json()["items"][0]["text"], "💬 Misi (ana) ha escrit a Luna.")

    def test_inbox_lists_messages_and_marks_them_read(self):
        self.write(self.client, self.mine, self.theirs, "primero")
        box = self.b.get(f"/api/pets/{self.theirs}/plaza").json()["chat"]["inbox"]
        self.assertEqual([(m["body"], m["unread"], m["from"]["name"]) for m in box], [("primero", True, "Misi")])
        self.assertEqual(self.b.post("/api/chat/read").status_code, 200)
        self.assertFalse(self.b.get(f"/api/pets/{self.theirs}/plaza").json()["chat"]["inbox"][0]["unread"])
        self.assertEqual(self.client.get(f"/api/pets/{self.mine}/plaza").json()["chat"]["inbox"], [])

    def test_only_friends_can_write(self):
        c = self.other_player_c()
        stranger = self.chipped_pet(c, "Rex")
        r = self.write(self.client, self.mine, stranger, "hola")
        self.assertEqual((r.status_code, r.json()["detail"]), (409, "No sois amigas."))

    def other_player_c(self):
        c = TestClient(self.client.app)
        self.assertEqual(c.post("/api/register", json={"email": "cris@example.com", "password": PW, "alias": "cris"}).status_code, 201)
        return c

    def test_thread_shows_both_sides_and_marks_read(self):
        self.write(self.client, self.mine, self.theirs, "hola")
        self.write(self.b, self.theirs, self.mine, "qué tal")
        d = self.thread(self.b, self.theirs, self.mine)
        self.assertEqual([(m["mine"], m["body"], m["unread"]) for m in d["messages"]], [(False, "hola", True), (True, "qué tal", False)])
        self.assertFalse(self.thread(self.b, self.theirs, self.mine)["messages"][0]["unread"])
        a = self.thread(self.client, self.mine, self.theirs)
        self.assertEqual([m["mine"] for m in a["messages"]], [True, False])
        self.assertEqual((a["blocker"], a["friend"]), ("", {"name": "Luna", "species": "cat"}))

    def test_thread_needs_friendship_and_ownership(self):
        c = self.other_player_c()
        stranger = self.chipped_pet(c, "Rex")
        self.assertEqual(self.client.get(f"/api/pets/{self.mine}/chat/{stranger}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/pets/{self.theirs}/chat/{self.mine}").status_code, 404)

    def test_three_unanswered_then_reply_unlocks(self):
        for i in range(3):
            self.assertEqual(self.write(self.client, self.mine, self.theirs, f"hola {i}").status_code, 200)
        r = self.write(self.client, self.mine, self.theirs, "otra")
        self.assertEqual(r.status_code, 409)
        self.assertIn("te responda", r.json()["detail"])
        self.assertIn("te responda", self.thread(self.client, self.mine, self.theirs)["blocker"])
        self.assertEqual(self.write(self.b, self.theirs, self.mine, "dime").status_code, 200)
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "ya").status_code, 200)

    def test_unanswered_block_expires_after_a_week(self):
        for i in range(3):
            self.write(self.client, self.mine, self.theirs, f"hola {i}")
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "otra").status_code, 409)
        with self.engine.begin() as c:
            c.execute(text("UPDATE messages SET at = at - INTERVAL 8 DAY"))
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "otra").status_code, 200)

    def test_daily_limit_per_friend(self):
        import chat as chat_mod
        with patch.object(chat_mod, "MAX_UNANSWERED", 99), patch.object(chat_mod, "DAILY_PER_FRIEND", 4):
            for i in range(4):
                self.assertEqual(self.write(self.client, self.mine, self.theirs, f"m{i}").status_code, 200)
            r = self.write(self.client, self.mine, self.theirs, "m5")
            self.assertEqual(r.status_code, 409)
            self.assertIn("mañana", r.json()["detail"])
            with self.engine.begin() as c:
                c.execute(text("UPDATE messages SET at = at - INTERVAL 1 DAY"))
            self.assertEqual(self.write(self.client, self.mine, self.theirs, "m6").status_code, 200)

    def test_old_messages_are_deleted(self):
        self.write(self.client, self.mine, self.theirs, "viejo")
        with self.engine.begin() as c:
            c.execute(text("UPDATE messages SET at = at - INTERVAL 31 DAY"))
        self.write(self.b, self.theirs, self.mine, "nuevo")
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM messages")).scalar(), 1)

    def test_gate_email_then_days_at_home_and_unlock_sticks(self):
        import achievements
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = NULL WHERE alias = 'ana'"))
        r = self.write(self.client, self.mine, self.theirs, "hola")
        self.assertEqual(r.status_code, 409)
        self.assertIn("confirma antes tu correo", r.json()["detail"])
        self.assertFalse(self.thread(self.client, self.mine, self.theirs)["text_ok"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET email_verified_at = NOW()"))
        with patch.object(achievements, "_home_days", return_value=3):
            r = self.write(self.client, self.mine, self.theirs, "hola")
            self.assertEqual(r.status_code, 409)
            self.assertIn("7 días en casa", r.json()["detail"])
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "hola").status_code, 200)
        with patch.object(achievements, "_home_days", return_value=0):
            self.assertTrue(self.thread(self.client, self.mine, self.theirs)["text_ok"])

    def test_bad_words_links_and_numbers_are_refused_and_not_stored(self):
        for bad in ("eres un i.d.i.o.t.a", "mira www.algo.com", "llámame al 600 123 456", "escríbeme a x@y.com"):
            r = self.write(self.client, self.mine, self.theirs, bad)
            self.assertEqual(r.status_code, 409, bad)
            self.assertIn("no se puede enviar", r.json()["detail"])
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "mi perra es genial").status_code, 200)
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT COUNT(*) FROM messages")).scalar(), 1)

    def test_empty_and_too_long_text_and_a_gap_between_messages(self):
        import chat as chat_mod
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "   ").status_code, 409)
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "a" * 81).status_code, 409)
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "b" * 80).status_code, 200)
        with patch.object(chat_mod, "MIN_GAP", timedelta(seconds=60)):
            r = self.write(self.b, self.theirs, self.mine, "y otra")
            self.assertEqual(r.status_code, 200)
            r = self.write(self.b, self.theirs, self.mine, "y otra más")
            self.assertEqual(r.status_code, 409)
            self.assertIn("Más despacio", r.json()["detail"])

    def test_report_hides_the_message_and_three_reports_suspend_writing(self):
        for i in range(3):
            self.write(self.client, self.mine, self.theirs, f"mensaje {i}")
            self.write(self.b, self.theirs, self.mine, "ok")
        ids = [m["id"] for m in self.thread(self.b, self.theirs, self.mine)["messages"] if m["body"].startswith("mensaje")]
        self.assertEqual(len(ids), 3)
        self.assertEqual(self.client.post("/api/chat/report", json={"message_id": ids[0]}).status_code, 404)
        for mid in ids:
            self.assertEqual(self.b.post("/api/chat/report", json={"message_id": mid}).status_code, 200)
        self.assertNotIn("mensaje 0", [m["body"] for m in self.thread(self.b, self.theirs, self.mine)["messages"]])
        r = self.write(self.client, self.mine, self.theirs, "otra vez")
        self.assertEqual(r.status_code, 409)
        self.assertIn("no puede escribir hasta el", r.json()["detail"])
        with self.engine.begin() as c:
            c.execute(text("UPDATE users SET is_admin = 1 WHERE alias = 'ana'"))
        rep = self.client.get("/api/admin/chat-reports").json()["reports"]
        self.assertEqual((len(rep), rep[0]["reported_by"], rep[0]["from"]), (3, "bea", "Misi (ana)"))
        self.assertTrue(rep[0]["banned_until"])
        self.assertEqual(self.b.get("/api/admin/chat-reports").status_code, 403)
        self.assertEqual(self.client.post(f"/api/admin/chat-reports/{self.mine}/lift").status_code, 200)
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "ya puedo").status_code, 200)

    def test_block_and_mute_stop_writing(self):
        r = self.b.post(f"/api/pets/{self.theirs}/chat/block", json={"to": self.mine, "on": True})
        self.assertEqual((r.status_code, r.json()["blocked"]), (200, True))
        self.assertTrue(self.thread(self.b, self.theirs, self.mine)["blocked"])
        r = self.write(self.client, self.mine, self.theirs, "hola")
        self.assertEqual(r.status_code, 409)
        self.assertIn("no puede recibir mensajes", r.json()["detail"])
        self.assertIn("Has bloqueado", self.write(self.b, self.theirs, self.mine, "hola").json()["detail"])
        self.b.post(f"/api/pets/{self.theirs}/chat/block", json={"to": self.mine, "on": False})
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "hola").status_code, 200)
        self.assertTrue(self.b.post("/api/account/chat-mute", json={"on": True}).json()["chat_muted"])
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "hola 2").status_code, 409)
        self.assertFalse(self.b.post("/api/account/chat-mute", json={"on": False}).json()["chat_muted"])
        self.assertEqual(self.write(self.client, self.mine, self.theirs, "hola 3").status_code, 200)

    def test_clear_hides_the_conversation_only_for_who_clears_it(self):
        self.write(self.client, self.mine, self.theirs, "antes")
        self.write(self.b, self.theirs, self.mine, "respuesta")
        self.assertEqual(self.client.post(f"/api/pets/{self.mine}/chat/{self.theirs}/clear").status_code, 200)
        self.assertEqual(self.thread(self.client, self.mine, self.theirs)["messages"], [])
        self.assertEqual(self.client.get(f"/api/pets/{self.mine}/plaza").json()["chat"]["inbox"], [])
        self.assertEqual([m["body"] for m in self.thread(self.b, self.theirs, self.mine)["messages"]], ["antes", "respuesta"])
        self.assertEqual(self.write(self.b, self.theirs, self.mine, "después").status_code, 200)
        self.assertEqual([m["body"] for m in self.thread(self.client, self.mine, self.theirs)["messages"]], ["después"])
        self.assertEqual(self.client.post(f"/api/pets/{self.theirs}/chat/{self.mine}/clear").status_code, 404)

    def test_socket_needs_a_session_and_the_same_origin(self):
        anon = TestClient(self.client.app)
        with self.assertRaises(WebSocketDisconnect):
            with anon.websocket_connect("/ws/chat"):
                pass
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("/ws/chat", headers={"origin": "https://evil.example"}):
                pass

    def test_socket_answers_ping_and_pushes_new_messages(self):
        with self.b.websocket_connect("/ws/chat") as ws:
            ws.send_text("ping")
            self.assertEqual(ws.receive_text(), "pong")
            self.assertTrue(self.thread(self.client, self.mine, self.theirs)["live"])
            self.write(self.client, self.mine, self.theirs, "hola")
            self.assertEqual(ws.receive_json(), {"type": "msg", "from_pet": self.mine, "to_pet": self.theirs})
        self.assertFalse(self.thread(self.client, self.mine, self.theirs)["live"])

    def test_chat_window_page_is_served(self):
        page = self.client.get("/static/chat.html")
        self.assertEqual(page.status_code, 200)
        self.assertIn("/ws/chat", page.text)


class FloorTest(Base):
    def setUp(self):
        super().setUp()
        self.pid = self.adopt()["id"]

    def set_floor(self, floor, level, peak=None):
        with self.engine.begin() as c:
            c.execute(text("REPLACE INTO pet_floors (pet_id, floor, level, peak, next_day) VALUES (:p, :f, :l, :k, :d)"),
                      {"p": self.pid, "f": floor, "l": level, "k": level if peak is None else peak, "d": pets.day_start(self.gnow())})

    def history(self, level, days, holiday=False):
        import floors

        now = self.gnow()
        today = pets.day_start(now)
        with Session(self.engine) as s:
            pet = s.get(db.Pet, self.pid)
            pet.born_at = pet.baseline_at = pet.ladder_reset_at = today - timedelta(days=20)
            if holiday:
                pet.pause_until = now + timedelta(days=3)
            s.merge(db.PetFloor(pet_id=pet.id, floor="bio", level=level, peak=level, next_day=today - timedelta(days=days)))
            s.flush()
            out = floors.view(s, pet, {}, now), floors.health(pet, now)
            s.rollback()
        return out

    def pyramid(self):
        py = self.pet(self.pid)["pyramid"]
        return {x["key"]: x for x in py["floors"]}, py

    def test_a_new_pet_starts_with_a_solid_base(self):
        floors_, py = self.pyramid()
        self.assertEqual(list(floors_), ["bio", "emo", "social", "train", "mind"])
        self.assertEqual(floors_["bio"]["held"], 100)
        self.assertEqual((py["alarm"], py["warn"]), ([], []))

    def test_each_abandoned_day_takes_a_bit_off_the_base(self):
        py, health = self.history(100, 3)
        level = 100.0
        for _ in range(3):
            level = level * 0.9 + health * 0.1
        self.assertEqual(py["floors"][0]["own"], round(level))

    def test_a_week_of_neglect_raises_the_alarm_and_a_few_days_only_warn(self):
        py, _ = self.history(100, 5)
        self.assertEqual((py["alarm"], "bio" in py["warn"]), ([], True))
        py, _ = self.history(100, 9)
        self.assertIn("bio", py["alarm"])

    def test_the_yellow_part_is_what_was_reached_and_got_lost(self):
        self.set_floor("bio", 60, peak=95)
        x = self.pyramid()[0]["bio"]
        self.assertEqual((x["held"], x["reached"]), (60, 95))

    def test_a_floor_never_holds_more_than_the_one_below(self):
        self.set_floor("bio", 40)
        self.set_floor("emo", 90)
        f, _ = self.pyramid()
        self.assertEqual((f["emo"]["own"], f["emo"]["held"], f["emo"]["reached"]), (90, 40, 90))

    def test_upper_floors_fill_with_points_up_to_twenty(self):
        with self.engine.begin() as c:
            c.execute(text("REPLACE INTO pet_points (pet_id, floor, points) VALUES (:p, 'mind', 10)"), {"p": self.pid})
        f, _ = self.pyramid()
        self.assertEqual((f["mind"]["own"], f["mind"]["points"]), (50, 10))

    def test_no_points_while_the_base_is_in_alarm(self):
        self.set_floor("bio", 30)
        q = self.pet(self.pid)["quest"]
        self.assertEqual(q["points"], 0)
        aff = self.pet(self.pid)["affection"]
        r = self.client.post(f"/api/pets/{self.pid}/quest/complete", json={"place": q["place"], "found": q["qty"]})
        self.assertEqual(r.status_code, 200)
        after = self.pet(self.pid)
        self.assertEqual(after["points"]["mind"], 0)
        self.assertGreater(after["affection"], aff)
        diary = [e["text"] for e in self.client.get(f"/api/pets/{self.pid}/diary").json()["entries"]]
        self.assertTrue(any("Sin puntos" in t for t in diary), diary)

    def test_a_pet_on_holiday_is_not_punished_for_the_days_it_is_away(self):
        py, _ = self.history(80, 5, holiday=True)
        self.assertEqual((py["floors"][0]["own"], py["alarm"]), (80, []))


class DailyNeedsTest(Base):
    def cover_all(self, pid):
        for need, n in pets.TARGETS["cat"].items():
            for _ in range(n):
                self.assertEqual(self.act(pid, need).status_code, 200)

    def test_the_goal_is_pending_until_every_need_is_covered(self):
        pid = self.adopt()["id"]
        d = self.pet(pid)["daily"]
        self.assertEqual((d["covered"], d["total"], d["done"]), (0, 4, False))
        self.act(pid, "food")
        self.assertEqual(self.pet(pid)["daily"]["covered"], 1)
        
    def test_covering_every_need_pays_once_and_is_written_in_the_diary(self):
        pid = self.adopt()["id"]
        before = self.pet(pid)
        self.cover_all(pid)
        after = self.pet(pid)
        self.assertTrue(after["daily"]["done"])
        self.assertGreater(after["affection"], before["affection"])
        diary = [e["text"] for e in self.client.get(f"/api/pets/{pid}/diary").json()["entries"]]
        self.assertEqual(sum(t.startswith("Necesidades del día cubiertas.") for t in diary), 1, diary)

    def test_it_pays_again_the_next_day(self):
        pid = self.adopt()["id"]
        self.cover_all(pid)
        self.advance(24)
        self.cover_all(pid)
        self.assertEqual(self.pet(pid)["daily"]["done"], True)

    def test_guests_have_no_daily_goal(self):
        g = TestClient(create_app(self.engine, secret=secrets.token_urlsafe(24)))
        self.assertEqual(g.post("/api/guest", json={"species": "cat"}).status_code, 201)
        pets_ = g.get("/api/state").json()["pets"]
        self.assertTrue(pets_ and all(p["daily"] is None for p in pets_))


class SocialPointsTest(PlazaBase):
    def friends(self):
        b = self.other_player()
        mine = self.chipped_pet(self.client, "Misi")
        theirs = self.chipped_pet(b, "Luna")
        for c, pid in ((self.client, mine), (b, theirs)):
            c.post("/api/shop/checkout", json={"items": {"vaccine": 1}})
            self.assertEqual(c.post(f"/api/pets/{pid}/clinic/vaccine").status_code, 200)
        self.client.post(f"/api/pets/{mine}/plaza/invite", json={"to": theirs})
        inv = b.get(f"/api/pets/{theirs}/plaza").json()["received"][0]["id"]
        b.post(f"/api/plaza/invitations/{inv}/accept")
        return b, mine, theirs

    def social(self, client, pid):
        return next(p for p in client.get("/api/state").json()["pets"] if p["id"] == pid)["points"]["social"]

    def test_a_new_friendship_gives_two_points_to_each_pet(self):
        b, mine, theirs = self.friends()
        self.assertEqual((self.social(self.client, mine), self.social(b, theirs)), (2, 2))

    def test_the_daily_cap_is_three_and_it_starts_again_tomorrow(self):
        b, mine, theirs = self.friends()
        self.assertEqual(self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs}).status_code, 200)
        self.assertEqual(self.social(self.client, mine), 3)
        self.advance(25)
        self.assertEqual(self.client.post(f"/api/pets/{mine}/meet/virtual", json={"to": theirs}).status_code, 200)
        self.assertEqual(self.social(self.client, mine), 4)

    def test_the_ball_game_gives_a_point_and_it_is_written_in_the_diary(self):
        pid = self.adopt()["id"]
        self.client.post("/api/shop/checkout", json={"items": {"ball": 1}})
        self.client.post(f"/api/pets/{pid}/ball/start")
        self.advance(0.01)
        self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 3})
        self.assertEqual(self.social(self.client, pid), 1)
        diary = [e["text"] for e in self.client.get(f"/api/pets/{pid}/diary").json()["entries"]]
        self.assertIn("Juego de la pelota. Necesidades sociales +1.", diary)

    def test_no_points_while_the_base_is_in_alarm(self):
        pid = self.adopt()["id"]
        self.pet(pid)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pet_floors SET level = 30, peak = 100 WHERE pet_id = :p AND floor = 'bio'"), {"p": pid})
        self.client.post("/api/shop/checkout", json={"items": {"ball": 1}})
        self.client.post(f"/api/pets/{pid}/ball/start")
        self.advance(0.01)
        self.client.post(f"/api/pets/{pid}/ball/finish", json={"hits": 3})
        self.assertEqual(self.social(self.client, pid), 0)
        diary = [e["text"] for e in self.client.get(f"/api/pets/{pid}/diary").json()["entries"]]
        self.assertIn("Juego de la pelota. Sin puntos: la base de la pirámide está en alarma.", diary)


class TrainPointsTest(SchoolBase):
    def train(self):
        return self.pet(self.pid)["points"]["train"]

    def test_a_passed_class_gives_one_point_and_a_failed_one_none(self):
        self.buy(2)
        self.play(mistakes=2)
        self.assertEqual(self.train(), 0)
        self.new_day()
        self.play()
        self.assertEqual(self.train(), pets.CFG["train_class"])
        diary = [e["text"] for e in self.client.get(f"/api/pets/{self.pid}/diary").json()["entries"]]
        self.assertIn("Clase aprobada. Entrenamiento amable +1.", diary)

    def test_learning_the_last_order_and_the_diploma_pay_their_own_points(self):
        with self.engine.begin() as c:
            for key in ("paw", "stay", "come"):
                c.execute(text("INSERT INTO school_skills (pet_id, skill, passes, learned_at) VALUES (:p, :k, 3, :n)"), {"p": self.pid, "k": key, "n": self.gnow()})
            c.execute(text("INSERT INTO school_skills (pet_id, skill, passes) VALUES (:p, 'sit', 2)"), {"p": self.pid})
        self.buy()
        self.assertTrue(self.play()["diploma"])
        self.assertEqual(self.train(), pets.CFG["train_class"] + pets.CFG["train_order"] + pets.CFG["train_diploma"])

    def test_no_points_while_the_base_is_in_alarm(self):
        self.pet(self.pid)
        with self.engine.begin() as c:
            c.execute(text("UPDATE pet_floors SET level = 30, peak = 100 WHERE pet_id = :p AND floor = 'bio'"), {"p": self.pid})
        self.buy()
        self.play()
        self.assertEqual(self.train(), 0)
