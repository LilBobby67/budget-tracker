import re
from urllib.parse import unquote

import pytest

import shared_projects as sp
from budget_data_manager import BudgetDataManager
from sync_cloud import CloudError


class Server:
    """The tables, with only the access rules the app reacts to (all of them live in supabase/schema.sql)."""

    def __init__(self):
        self.tables = {"trips": {}, "trip_members": {}, "trip_items": {}, "trip_removed": {}, "trip_debts": {}}
        self.keys = {"trips": ("id",), "trip_members": ("trip_id", "user_id"), "trip_items": ("trip_id", "owner", "uid"),
                     "trip_removed": ("trip_id", "user_id"), "trip_debts": ("trip_id", "creditor", "uid", "debtor")}

    def rest(self, session, method, path, body=None, prefer=""):
        table, _, query = path.partition("?")
        rows = self.tables[table]
        if method == "POST":
            for row in body if isinstance(body, list) else [body]:
                key = tuple(row[k] for k in self.keys[table])
                if table == "trip_members" and key in self.tables["trip_removed"]:
                    raise CloudError("server", "new row violates row-level security policy")
                if "ignore-duplicates" in prefer and key in rows:
                    continue
                rows[key] = {"owner": session["user_id"], **row} if table == "trips" else dict(row)
            return None
        wanted = dict(re.findall(r"(\w+)=eq\.([^&]+)", query))
        among = re.search(r"uid=in\.\((.*)\)", query)
        hit = [k for k, row in rows.items() if all(str(row[f]).lower() == v.lower() for f, v in wanted.items())
               and (not among or row["uid"] in [unquote(x.strip('"')) for x in among[1].split(",")])]
        if method == "PATCH":
            for k in hit:
                rows[k].update(body)
            return None
        if method == "DELETE":
            for k in hit:
                del rows[k]
                if table == "trip_members":  # the database drops their purchases with them
                    items = self.tables["trip_items"]
                    for gone in [i for i in items if i[:2] == k]:
                        del items[gone]
            return None
        return [dict(rows[k]) for k in hit]


class Engine:
    def __init__(self, server, user):
        self.cloud, self.user = server, user

    def _session(self):
        return {"user_id": self.user}, {}


def person(tmp_path, server, user):
    folder = tmp_path / user
    folder.mkdir()
    return BudgetDataManager(base_dir=str(folder)), sp.Trips(Engine(server, user))


def buy(data, project_id, what, price):
    return data.add_entry({"description": what, "price": price, "project": project_id, "comment": "private"})


def test_two_people_see_each_others_purchases_and_changes(tmp_path):
    server = Server()
    anna, anna_trips = person(tmp_path, server, "anna")
    ben, ben_trips = person(tmp_path, server, "ben")
    trip = anna.add_project("Riga")["id"]
    share = anna_trips.start(anna, trip, "Anna")
    hotel = buy(anna, trip, "Hotel", 400)

    joined = ben_trips.join(ben, "  " + sp.invite_code(share) + "\n", "Ben")
    assert ben.get_project(joined)["name"] == "Riga"
    buy(ben, joined, "Fuel", 60)

    anna_trips.refresh(share, sp.my_items(anna, trip))
    view = ben_trips.refresh(ben.get_project(joined)["share"], sp.my_items(ben, joined))
    assert view["members"] == {"anna": "Anna", "ben": "Ben"}
    assert {(i["owner"], i["description"]) for i in view["items"]} == {("anna", "Hotel"), ("ben", "Fuel")}
    assert sp.totals(view["items"]) == {anna.currency: 460.0}

    stored = str(server.tables)
    assert "Hotel" not in stored and "Riga" not in stored and "private" not in stored and share["key"] not in stored

    anna.delete_entry(hotel["id"])
    assert [i["description"] for i in anna_trips.refresh(share, sp.my_items(anna, trip))["items"]] == ["Fuel"]


def test_leaving_keeps_the_budget_and_a_shared_project_cannot_be_deleted(tmp_path):
    server = Server()
    anna, trips = person(tmp_path, server, "anna")
    trip = anna.add_project("Riga")["id"]
    trips.start(anna, trip, "Anna")
    assert not anna.delete_project(trip)
    buy(anna, trip, "Hotel", 400)
    trips.leave(anna, trip)
    assert "share" not in anna.get_project(trip) and len(anna.project_entries(trip)) == 1
    assert not server.tables["trip_members"]


def test_the_creator_can_remove_a_person_who_then_cannot_come_back(tmp_path):
    server = Server()
    anna, anna_trips = person(tmp_path, server, "anna")
    ben, ben_trips = person(tmp_path, server, "ben")
    share = anna_trips.start(anna, anna.add_project("Riga")["id"], "Anna")
    joined = ben_trips.join(ben, sp.invite_code(share), "Ben")
    buy(ben, joined, "Fuel", 60)
    theirs = ben.get_project(joined)["share"]
    view = ben_trips.refresh(theirs, sp.my_items(ben, joined))
    assert view["owner"] == "anna" and len(view["items"]) == 1

    anna_trips.remove(share, "ben")
    view = anna_trips.refresh(share, {})
    assert view["members"] == {"anna": "Anna"} and not view["items"]
    with pytest.raises(sp.Removed):
        ben_trips.refresh(theirs, sp.my_items(ben, joined))
    assert len(ben.project_entries(joined)) == 1  # still in their budget
    ben.set_project_share(joined, None)
    with pytest.raises(sp.Removed):
        ben_trips.join(ben, sp.invite_code(share), "Ben")


def words(key, **parts):
    return f"{key} {parts}"


def test_a_split_is_entered_in_each_budget_once_when_paid(tmp_path):
    server = Server()
    anna, anna_trips = person(tmp_path, server, "anna")
    ben, ben_trips = person(tmp_path, server, "ben")
    trip = anna.add_project("Riga")["id"]
    share = anna_trips.start(anna, trip, "Anna")
    hotel = buy(anna, trip, "Hotel", 150)
    theirs = ben.get_project(ben_trips.join(ben, sp.invite_code(share), "Ben"))["share"]

    view = anna_trips.refresh(share, sp.my_items(anna, trip))
    anna_trips.split(share, view["items"][0], sp.split_evenly(150, list(view["members"]), "anna"))
    view = ben_trips.refresh(theirs, {})
    assert [d["amount"] for d in view["debts"]] == [75.0]
    assert sp.settle(ben, theirs, view, words) and not ben.entries  # pending costs nothing yet
    assert sp.owed(ben) == {share["trip"]: 1}
    assert "Hotel" not in str(server.tables["trip_debts"])

    ben_trips.pay(theirs, "anna", view["debts"][0]["uid"])
    for data, trips, s in ((ben, ben_trips, theirs), (anna, anna_trips, share)):
        for _twice in range(2):
            sp.settle(data, s, trips.refresh(s, None), words)
    assert [e["price"] for e in ben.entries] == [75.0] and "project" not in ben.entries[0]
    assert [i["amount"] for i in anna.extra_incomes] == [75.0]
    assert sum(i["price"] for i in anna_trips.refresh(share, None)["items"]) == 150.0  # not counted twice
    assert not sp.owed(ben)

    ben.delete_entry(ben.entries[0]["id"])  # deleted on purpose: it does not come back
    sp.settle(ben, theirs, ben_trips.refresh(theirs, None), words)
    assert not ben.entries
    again = BudgetDataManager(base_dir=ben.base_dir)
    assert len(again.settled_debts) == 1

    anna_trips.cancel(share, hotel["uid"], "ben")  # too late once paid
    assert server.tables["trip_debts"]


def test_uneven_cents_stay_with_the_payer_and_a_deleted_purchase_asks_nothing(tmp_path):
    assert sp.split_evenly(100, ["a", "b", "c"], "a") == {"b": 33.33, "c": 33.33}
    server = Server()
    anna, trips = person(tmp_path, server, "anna")
    trip = anna.add_project("Riga")["id"]
    share = trips.start(anna, trip, "Anna")
    hotel = buy(anna, trip, "Hotel", 150)
    view = trips.refresh(share, sp.my_items(anna, trip))
    trips.split(share, view["items"][0], {"ben": 40.0})
    assert server.tables["trip_debts"]
    anna.delete_entry(hotel["id"])
    trips.refresh(share, sp.my_items(anna, trip))
    assert not server.tables["trip_debts"]


def test_joining_does_not_merge_into_ones_own_project_of_the_same_name(tmp_path):
    server = Server()
    anna, anna_trips = person(tmp_path, server, "anna")
    ben, ben_trips = person(tmp_path, server, "ben")
    share = anna_trips.start(anna, anna.add_project("Riga")["id"], "Anna")
    own = ben.add_project("Riga")["id"]
    joined = ben_trips.join(ben, sp.invite_code(share), "Ben")
    assert joined != own and ben.get_project(joined)["name"] == "Riga 2"
    assert ben_trips.join(ben, sp.invite_code(share), "Ben") == joined


def test_a_code_that_is_not_one_is_refused():
    for bad in ("", "abc", "ä" * 64):
        with pytest.raises(sp.BadCode):
            sp.read_code(bad)
