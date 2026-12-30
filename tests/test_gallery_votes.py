import unittest
from datetime import datetime, timedelta

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.db import Base
from app.main import app
from app.models import PersonaHub, User, Vote, VoteTarget


class GalleryVoteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.db.add_all(User(id=i, username=f"user{i}", password_hash="unused") for i in (1, 2))
        self.vote_queries = []

        @event.listens_for(engine, "before_cursor_execute")
        def record_votes(conn, cursor, statement, parameters, context, executemany):
            if "FROM votes" in statement:
                self.vote_queries.append((statement, parameters))

    def add_items(self, count):
        for i in range(1, count + 1):
            self.db.add(PersonaHub(
                id=i, source_user_id=1 if i % 2 else 2,
                name="match" if i == 2 else f"item{i}",
                prompt="match" if i == 3 else "example",
                uses_count=2 if i == 4 else 0,
                created_at=datetime(2025, 1, 1) + timedelta(minutes=i),
            ))

    async def gallery(self, params="", user=None):
        self.db.commit()
        self.vote_queries.clear()
        endpoint = next(route.endpoint for route in app.routes if route.path == "/personas")
        request = Request({"type": "http", "query_string": params.encode()})
        response = await endpoint(request, db=self.db, user=user)
        return response.context["items"]

    async def test_rank_and_liked_state_match_individual_vote_sums(self):
        self.add_items(5)
        self.db.add_all([
            Vote(user_id=1, target_type=VoteTarget.persona, target_id=1, value=1),
            Vote(user_id=2, target_type=VoteTarget.persona, target_id=1, value=1),
            Vote(user_id=1, target_type=VoteTarget.persona, target_id=2, value=-1),
            Vote(user_id=2, target_type=VoteTarget.persona, target_id=3, value=1),
            Vote(user_id=1, target_type=VoteTarget.persona, target_id=4, value=0),
            Vote(user_id=1, target_type=VoteTarget.question, target_id=3, value=1),
        ])
        self.db.commit()
        expected = []
        for item in self.db.query(PersonaHub).order_by(PersonaHub.created_at.desc()):
            votes = self.db.query(Vote.value).filter(
                Vote.target_type == VoteTarget.persona, Vote.target_id == item.id
            )
            expected.append((item.id, sum(value for (value,) in votes), item.uses_count))
        expected.sort(key=lambda row: row[1] * 2 + row[2], reverse=True)

        user = self.db.get(User, 1)
        items = await self.gallery(user=user)
        self.assertEqual([(it["id"], it["likes"], it["uses"]) for it in items], expected)
        self.assertEqual([it["id"] for it in items], [1, 4, 3, 5, 2])
        self.assertEqual([it["id"] for it in items if it["liked"]], [1])
        self.assertEqual(len(self.vote_queries), 2)  # totals and current user's likes

        for params, viewer, ids in [
            ("sort=new", user, [5, 4, 3, 2, 1]),
            ("q=match", user, [3, 2]),
            ("mine=1", user, [1, 3, 5]),
            ("mine=1&q=match", user, [3]),
            ("mine=1", None, [1, 4, 3, 5, 2]),
        ]:
            with self.subTest(params=params, viewer=viewer):
                items = await self.gallery(params, viewer)
                self.assertEqual([it["id"] for it in items], ids)
                if viewer is None:
                    self.assertFalse(any(it["liked"] for it in items))

    async def test_empty_search_needs_no_vote_totals(self):
        self.add_items(2)
        self.assertEqual(await self.gallery("q=absent"), [])
        self.assertEqual(self.vote_queries, [])

    async def test_large_gallery_uses_one_query_without_one_parameter_per_item(self):
        self.add_items(1001)
        for params, size in [("q=match", 2), ("", 1001)]:
            items = await self.gallery(params)
            self.assertEqual(len(items), size)
            self.assertTrue(all(it["likes"] == 0 for it in items))
            self.assertEqual(len(self.vote_queries), 1)
            statement, parameters = self.vote_queries[0]
            self.assertIn("GROUP BY", statement.upper())
            self.assertLess(len(parameters), 10)
