import unittest
from datetime import datetime, timedelta

from fastapi import Request
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.db import Base
from app.main import app
from app.models import Answer, Question, User, Vote, VoteTarget


class HomeHotSortTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = Session(engine)
        self.addCleanup(self.db.close)
        self.vote_queries = []

        @event.listens_for(engine, "before_cursor_execute")
        def record_votes(conn, cursor, statement, parameters, context, executemany):
            if "FROM votes" in statement and "question" in parameters:
                self.vote_queries.append(statement)

    def add_questions(self, count):
        for i in range(1, count + 1):
            self.db.add(Question(id=i, title=str(i), created_at=datetime(2025, 1, 1) + timedelta(days=i)))
        self.db.add_all(User(id=i, username=f"user{i}", password_hash="unused") for i in (1, 2))

    async def home_ids(self, sort="hot"):
        self.db.commit()
        self.vote_queries.clear()
        home = next(route.endpoint for route in app.routes if route.path == "/")
        request = Request({"type": "http", "query_string": f"sort={sort}".encode()})
        response = await home(request, db=self.db, user=None)
        return [q.id for q in response.context["questions"]]

    async def test_empty_home_skips_question_votes(self):
        self.assertEqual(await self.home_ids(), [])
        self.assertEqual(self.vote_queries, [])

    async def test_hot_keeps_ties_in_recency_order_and_counts_answer_heat(self):
        self.add_questions(5)
        self.db.add(Answer(id=4, question_id=2, persona="a", content="answer"))
        self.db.add_all([
            Vote(user_id=1, target_type=VoteTarget.question, target_id=1, value=1),
            Vote(user_id=2, target_type=VoteTarget.question, target_id=1, value=1),
            Vote(user_id=1, target_type=VoteTarget.question, target_id=4, value=-1),
            Vote(user_id=1, target_type=VoteTarget.answer, target_id=4, value=1),
        ])

        self.assertEqual(await self.home_ids(), [2, 1, 5, 3, 4])
        self.assertEqual(len(self.vote_queries), 1)
        self.assertIn("GROUP BY", self.vote_queries[0].upper())
        self.assertEqual(await self.home_ids("new"), [5, 4, 3, 2, 1])
        self.assertEqual(self.vote_queries, [])

    async def test_hot_ranks_only_the_latest_200_and_returns_50(self):
        self.add_questions(201)
        self.db.add(Vote(user_id=1, target_type=VoteTarget.question, target_id=1, value=1))
        self.assertEqual(await self.home_ids(), list(range(201, 151, -1)))
        self.assertEqual(len(self.vote_queries), 1)
