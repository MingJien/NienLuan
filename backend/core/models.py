from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


def uid():
    return str(uuid4())


def utcnow():
    return datetime.now(timezone.utc)


class Collection(Base):
    __tablename__ = 'collections'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    name_key: Mapped[str] = mapped_column(String(240), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Document(Base):
    __tablename__ = 'documents'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(8), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    collection_id: Mapped[str] = mapped_column(ForeignKey('collections.id', ondelete='RESTRICT'), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), default='', nullable=False)
    author: Mapped[str] = mapped_column(String(255), default='', nullable=False)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, default='', nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    assets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extraction: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    collection: Mapped[Collection] = relationship(lazy='joined')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Check(Base):
    __tablename__ = 'checks'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    covered_words: Mapped[int] = mapped_column(Integer, nullable=False)
    similarity: Mapped[float] = mapped_column(Float, nullable=False)
    source_count: Mapped[int] = mapped_column(Integer, nullable=False)
    match_count: Mapped[int] = mapped_column(Integer, nullable=False)
    options: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    matches: Mapped[list['Match']] = relationship('Match', cascade='all, delete-orphan', back_populates='check', order_by='Match.start_char')


class Match(Base):
    __tablename__ = 'matches'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    check_id: Mapped[str] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), index=True, nullable=False)
    document_id: Mapped[str | None] = mapped_column(ForeignKey('documents.id', ondelete='SET NULL'), nullable=True)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_key: Mapped[str] = mapped_column(String(36), nullable=False)  # Immutable original UUID, survives source deletion.
    start_token: Mapped[int] = mapped_column(Integer, nullable=False)
    end_token: Mapped[int] = mapped_column(Integer, nullable=False)
    start_char: Mapped[int] = mapped_column(Integer, nullable=False)
    end_char: Mapped[int] = mapped_column(Integer, nullable=False)
    source_start_char: Mapped[int] = mapped_column(Integer, nullable=False)
    source_end_char: Mapped[int] = mapped_column(Integer, nullable=False)
    source_excerpt: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reference: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    check: Mapped[Check] = relationship('Check', back_populates='matches')


class CheckJob(Base):
    __tablename__ = 'check_jobs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), index=True, nullable=False, default='queued')
    total_sources: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_sources: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_source: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    check_id: Mapped[str | None] = mapped_column(ForeignKey('checks.id', ondelete='SET NULL'), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class CheckSource(Base):
    __tablename__ = 'check_sources'
    __table_args__ = (UniqueConstraint('check_id', 'source_key'), UniqueConstraint('job_id', 'source_key'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey('check_jobs.id', ondelete='SET NULL'), index=True, nullable=True)
    check_id: Mapped[str | None] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), index=True, nullable=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey('documents.id', ondelete='SET NULL'), nullable=True)
    source_key: Mapped[str] = mapped_column(String(36), nullable=False)
    source_name: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    assets: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reference: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class JobUpload(Base):
    __tablename__ = 'job_uploads'
    job_id: Mapped[str] = mapped_column(ForeignKey('check_jobs.id', ondelete='CASCADE'), primary_key=True)
    payload: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)


class CheckAnalysis(Base):
    __tablename__ = 'check_analysis'
    check_id: Mapped[str] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)


class CheckReview(Base):
    __tablename__ = 'check_reviews'
    check_id: Mapped[str] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rules: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    exclusions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MatchReview(Base):
    __tablename__ = 'match_reviews'
    match_id: Mapped[str] = mapped_column(ForeignKey('matches.id', ondelete='CASCADE'), primary_key=True)
    check_id: Mapped[str] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default='unreviewed')
    comment: Mapped[str] = mapped_column(Text, nullable=False, default='')
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReviewRevision(Base):
    __tablename__ = 'review_revisions'
    __table_args__ = (UniqueConstraint('check_id', 'version'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    check_id: Mapped[str] = mapped_column(ForeignKey('checks.id', ondelete='CASCADE'), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class QualityRun(Base):
    __tablename__ = 'quality_runs'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='queued', index=True)
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_case: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


Index('ix_matches_check_source', Match.check_id, Match.document_id)
Index('ix_documents_created_id', Document.created_at, Document.id)
Index('ix_checks_created_id', Check.created_at, Check.id)
