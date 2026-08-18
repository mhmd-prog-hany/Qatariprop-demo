"""
infrastructure/database/types.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Portable column types shared across ORM models.

PortableJSONB
-------------
Production runs exclusively on PostgreSQL, where JSONB is the right
choice (indexable, binary storage). Some unit tests build their models
against an in-memory SQLite engine for speed/isolation and don't have
a `visit_JSONB` compiler — using raw `postgresql.JSONB` there blows up
at `Base.metadata.create_all()`.

`PortableJSONB` keeps native JSONB on PostgreSQL and transparently
falls back to the generic `JSON` type on every other dialect (SQLite
in tests), so the same ORM models work in both contexts.
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

PortableJSONB = JSONB().with_variant(sa.JSON(), "sqlite")

# SQLite only treats a single-column `INTEGER PRIMARY KEY` (the rowid
# alias) as auto-incrementing; a `BIGINT PRIMARY KEY` is not special-
# cased, so inserts with no explicit id fail with a NOT NULL error.
# PostgreSQL has no such restriction. Models that use BigInteger
# primary keys but are exercised against an in-memory SQLite engine
# in unit tests should use this variant instead of plain `BigInteger`.
PortableBigIntegerPK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
