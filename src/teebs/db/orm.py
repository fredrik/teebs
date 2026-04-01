"""SQLAlchemy ORM models — persistence only.

No other components should import these directly. Use the Database class
and Pydantic models (to_info / update_from) as the interface.
"""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from teebs.models import AlbumInfo, ArtistRef, TrackInfo


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Core entities
# ---------------------------------------------------------------------------


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    sort_name: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(default=None, unique=True)

    __table_args__ = (Index("idx_artist_name", "name"),)


class Album(Base):
    __tablename__ = "albums"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    year: Mapped[int | None] = mapped_column(default=None)
    month: Mapped[int | None] = mapped_column(default=None)
    day: Mapped[int | None] = mapped_column(default=None)
    original_year: Mapped[int | None] = mapped_column(default=None)
    original_month: Mapped[int | None] = mapped_column(default=None)
    original_day: Mapped[int | None] = mapped_column(default=None)
    country: Mapped[str] = mapped_column(default="")
    label: Mapped[str] = mapped_column(default="")
    catalognum: Mapped[str] = mapped_column(default="")
    albumstatus: Mapped[str] = mapped_column(default="")
    albumdisambig: Mapped[str] = mapped_column(default="")
    comp: Mapped[bool] = mapped_column(default=False)
    disctotal: Mapped[int | None] = mapped_column(default=None)
    tracktotal: Mapped[int | None] = mapped_column(default=None)
    media: Mapped[str] = mapped_column(default="")
    script: Mapped[str] = mapped_column(default="")
    language: Mapped[str] = mapped_column(default="")
    barcode: Mapped[str] = mapped_column(default="")
    artpath: Mapped[str | None] = mapped_column(default=None)
    added: Mapped[float] = mapped_column(default=0.0)

    # Relationships
    tracks: Mapped[list[Track]] = relationship(
        back_populates="album", cascade="all, delete-orphan"
    )
    artist_credits: Mapped[list[ArtistCredit]] = relationship(
        back_populates="album",
        foreign_keys="ArtistCredit.album_id",
        cascade="all, delete-orphan",
    )
    genres: Mapped[list[AlbumGenre]] = relationship(cascade="all, delete-orphan")
    external_ids: Mapped[list[ExternalID]] = relationship(
        foreign_keys="ExternalID.album_id", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("idx_album_title", "title"),)

    def to_info(self) -> AlbumInfo:
        return AlbumInfo(
            title=self.title,
            artists=[ac.to_artist_ref() for ac in self.artist_credits],
            year=self.year,
            month=self.month,
            day=self.day,
            original_year=self.original_year,
            original_month=self.original_month,
            original_day=self.original_day,
            country=self.country,
            label=self.label,
            catalognum=self.catalognum,
            albumstatus=self.albumstatus,
            albumdisambig=self.albumdisambig,
            comp=self.comp,
            disctotal=self.disctotal,
            tracktotal=self.tracktotal,
            media=self.media,
            script=self.script,
            language=self.language,
            barcode=self.barcode,
            genres=[ag.genre.name for ag in self.genres],
            external_ids={eid.kind: eid.value for eid in self.external_ids},
        )

    def update_from(self, info: AlbumInfo) -> None:
        self.title = info.title
        self.year = info.year
        self.month = info.month
        self.day = info.day
        self.original_year = info.original_year
        self.original_month = info.original_month
        self.original_day = info.original_day
        self.country = info.country
        self.label = info.label
        self.catalognum = info.catalognum
        self.albumstatus = info.albumstatus
        self.albumdisambig = info.albumdisambig
        self.comp = info.comp
        self.disctotal = info.disctotal
        self.tracktotal = info.tracktotal
        self.media = info.media
        self.script = info.script
        self.language = info.language
        self.barcode = info.barcode


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(primary_key=True)
    path: Mapped[str] = mapped_column(unique=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"), default=None)

    # Track metadata
    title: Mapped[str] = mapped_column(default="")
    track: Mapped[int | None] = mapped_column(default=None)
    disc: Mapped[int | None] = mapped_column(default=None)
    disctitle: Mapped[str] = mapped_column(default="")
    lyrics: Mapped[str] = mapped_column(default="")
    comments: Mapped[str] = mapped_column(default="")
    bpm: Mapped[int | None] = mapped_column(default=None)
    initial_key: Mapped[str | None] = mapped_column(default=None)
    length: Mapped[float | None] = mapped_column(default=None)

    # Audio properties (read-only from file)
    bitrate: Mapped[int | None] = mapped_column(default=None)
    bitrate_mode: Mapped[str] = mapped_column(default="")
    samplerate: Mapped[int | None] = mapped_column(default=None)
    bitdepth: Mapped[int | None] = mapped_column(default=None)
    channels: Mapped[int | None] = mapped_column(default=None)
    format: Mapped[str] = mapped_column(default="")
    encoder: Mapped[str] = mapped_column(default="")

    # Housekeeping
    mtime: Mapped[float] = mapped_column(default=0.0)
    added: Mapped[float] = mapped_column(default=0.0)

    # Relationships
    album: Mapped[Album | None] = relationship(back_populates="tracks")
    artist_credits: Mapped[list[ArtistCredit]] = relationship(
        back_populates="track",
        foreign_keys="ArtistCredit.track_id",
        cascade="all, delete-orphan",
    )
    genres: Mapped[list[TrackGenre]] = relationship(cascade="all, delete-orphan")
    external_ids: Mapped[list[ExternalID]] = relationship(
        foreign_keys="ExternalID.track_id", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("idx_track_album_id", "album_id"),
        Index("idx_track_title", "title"),
    )

    def to_info(self) -> TrackInfo:
        return TrackInfo(
            title=self.title,
            artists=[ac.to_artist_ref() for ac in self.artist_credits],
            album=self.album.title if self.album else "",
            year=self.album.year if self.album else None,
            track=self.track,
            disc=self.disc,
            disctitle=self.disctitle,
            genres=[tg.genre.name for tg in self.genres],
            length=self.length,
            lyrics=self.lyrics,
            comments=self.comments,
            bpm=self.bpm,
            initial_key=self.initial_key,
            external_ids={eid.kind: eid.value for eid in self.external_ids},
        )

    def update_from(self, info: TrackInfo) -> None:
        self.title = info.title
        self.track = info.track
        self.disc = info.disc
        self.disctitle = info.disctitle
        self.lyrics = info.lyrics
        self.comments = info.comments
        self.bpm = info.bpm
        self.initial_key = info.initial_key
        self.length = info.length


# ---------------------------------------------------------------------------
# Artist credits
# ---------------------------------------------------------------------------


class ArtistCredit(Base):
    __tablename__ = "artist_credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    artist_id: Mapped[int] = mapped_column(ForeignKey("artists.id"))
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"), default=None)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"), default=None)
    role: Mapped[str] = mapped_column(default="artist")
    credited_name: Mapped[str] = mapped_column(default="")
    join_phrase: Mapped[str] = mapped_column(default="")
    position: Mapped[int] = mapped_column(default=0)

    artist: Mapped[Artist] = relationship()
    album: Mapped[Album | None] = relationship(back_populates="artist_credits")
    track: Mapped[Track | None] = relationship(back_populates="artist_credits")

    __table_args__ = (
        Index("idx_credit_album", "album_id"),
        Index("idx_credit_track", "track_id"),
        Index("idx_credit_artist", "artist_id"),
    )

    def to_artist_ref(self) -> ArtistRef:
        return ArtistRef(
            name=self.artist.name,
            sort_name=self.artist.sort_name,
            credited_name=self.credited_name,
            join_phrase=self.join_phrase,
            role=self.role,
            mb_id=self.artist.mb_id,
        )


# ---------------------------------------------------------------------------
# Genres
# ---------------------------------------------------------------------------


class Genre(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)


class AlbumGenre(Base):
    __tablename__ = "album_genres"

    album_id: Mapped[int] = mapped_column(ForeignKey("albums.id"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id"), primary_key=True)

    genre: Mapped[Genre] = relationship()


class TrackGenre(Base):
    __tablename__ = "track_genres"

    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id"), primary_key=True)
    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id"), primary_key=True)

    genre: Mapped[Genre] = relationship()


# ---------------------------------------------------------------------------
# External IDs
# ---------------------------------------------------------------------------


class ExternalID(Base):
    __tablename__ = "external_ids"

    id: Mapped[int] = mapped_column(primary_key=True)
    album_id: Mapped[int | None] = mapped_column(ForeignKey("albums.id"), default=None)
    track_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id"), default=None)
    source: Mapped[str]
    kind: Mapped[str]
    value: Mapped[str]

    __table_args__ = (
        UniqueConstraint("album_id", "track_id", "source", "kind"),
        Index("idx_ext_lookup", "source", "kind", "value"),
        Index("idx_ext_album", "album_id"),
        Index("idx_ext_track", "track_id"),
    )


# ---------------------------------------------------------------------------
# Source layer
# ---------------------------------------------------------------------------


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    priority: Mapped[int] = mapped_column(default=0)
    enabled: Mapped[bool] = mapped_column(default=True)

    __table_args__ = (Index("idx_source_name", "name"),)


class SourceValue(Base):
    __tablename__ = "source_values"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[int]
    field: Mapped[str]
    value: Mapped[str]
    confidence: Mapped[float] = mapped_column(default=1.0)
    fetched_at: Mapped[float] = mapped_column(default=0.0)

    source: Mapped[Source] = relationship()

    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "entity_id", "field"),
        Index("idx_sv_entity", "entity_type", "entity_id"),
        Index("idx_sv_source", "source_id"),
        Index("idx_sv_field", "entity_type", "entity_id", "field"),
    )


class SourceMatch(Base):
    __tablename__ = "source_matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[int]
    external_type: Mapped[str]
    external_id: Mapped[str]
    confidence: Mapped[float] = mapped_column(default=0.0)
    matched_at: Mapped[float] = mapped_column(default=0.0)

    source: Mapped[Source] = relationship()

    __table_args__ = (
        UniqueConstraint("source_id", "entity_type", "entity_id", "external_type"),
        Index("idx_sm_entity", "entity_type", "entity_id"),
        Index("idx_sm_external", "source_id", "external_type", "external_id"),
    )


class PendingChange(Base):
    __tablename__ = "pending_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    entity_type: Mapped[str]
    entity_id: Mapped[int]
    field: Mapped[str]
    old_value: Mapped[str | None] = mapped_column(default=None)
    new_value: Mapped[str]
    confidence: Mapped[float] = mapped_column(default=0.0)
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[float] = mapped_column(default=0.0)
    reviewed_at: Mapped[float | None] = mapped_column(default=None)
    reviewed_by: Mapped[str | None] = mapped_column(default=None)

    source: Mapped[Source] = relationship()

    __table_args__ = (
        Index("idx_pc_status", "status"),
        Index("idx_pc_entity", "entity_type", "entity_id"),
    )


# ---------------------------------------------------------------------------
# MB entities (populated during matching)
# ---------------------------------------------------------------------------


class ReleaseGroup(Base):
    __tablename__ = "release_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(default=None, unique=True)
    primary_type: Mapped[str] = mapped_column(default="")
    secondary_types: Mapped[str] = mapped_column(default="")

    __table_args__ = (Index("idx_rg_title", "title"),)


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(default=None, unique=True)
    length: Mapped[float | None] = mapped_column(default=None)

    __table_args__ = (Index("idx_recording_title", "title"),)


class Work(Base):
    __tablename__ = "works"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(default="")
    mb_id: Mapped[str | None] = mapped_column(default=None, unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("works.id"), default=None)

    __table_args__ = (
        Index("idx_work_title", "title"),
        Index("idx_work_parent", "parent_id"),
    )


class RecordingWork(Base):
    __tablename__ = "recording_works"

    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id"), primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("works.id"), primary_key=True)
