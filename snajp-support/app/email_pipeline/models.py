"""Interna modeller för email-pipelinen."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .studs import Studs


@dataclass
class InboundAttachment:
    filename: str
    content_type: str
    data_url: str | None  # data:...;base64,... — None om för stor/ej lagrad
    is_image: bool
    size_bytes: int = 0


@dataclass
class InboundEmail:
    provider: str
    provider_message_id: str
    from_email: str
    from_name: str | None
    subject: str
    body_text: str
    received_at: str | None = None
    attachments: list[InboundAttachment] = field(default_factory=list)
    # IMAP-UID:t mejlet hämtades med (PEEK, utan att röra \Seen). Pollern
    # markerar läst FÖRST efter lyckad ingest — se imap.mark_seen. None för
    # mock och API-ingest, som inte har någon server att markera på.
    imap_uid: str | None = None
    # Utskick enligt headers (List-Unsubscribe, Auto-Submitted, Precedence …).
    # Klassningens första regel: ett automatiskt utskick är aldrig ett ärende.
    automatutskick: bool = False
    # Brevlådan mejlet hämtades från — dess syfte (support/leads) styr klassningen.
    mailbox_id: str | None = None
    # Mejlet var läst på servern (\Seen) när Snajp hämtade det: en människa
    # har öppnat det i brevlådan. Det kvalificeras och får utkast som vanligt,
    # men skickas aldrig av sig självt (Anton 2026-11-23, migration 150).
    last_i_brevladan: bool = False
    # Mejlet var dessutom besvarat från brevlådan (\Answered). Bara då skrivs
    # inget utkast: det går till manuell hantering.
    besvarat_i_brevladan: bool = False
    # Mottagarna enligt mejlets huvuden (To, Cc, Delivered-To med flera), i
    # gemener. Svarsmottagningen läser trådens kod ur dem (migration 186,
    # email_pipeline/svarsmottagning.py). Sparas inte på mejlraden.
    till: list[str] = field(default_factory=list)
    # Huvudena Authentication-Results i mejlets ordning (överst först, den
    # mottagarservern själv satte). Svarsmottagningen skickar ett mejl till en
    # Snajp-adress vidare bara när den översta godkänt DMARC eller SPF för
    # From-domänen (akthet.fran_styrkt). Med MEJLINGANG_PA sparas den översta
    # raden och utfallet på mejlraden (migration 221, akthet.att_spara).
    autentisering: list[str] = field(default_factory=list)
    # Mejlet bär Snajps eget märke: huvudet X-Snajp-Notis, eller kopians
    # Message-ID-märke i In-Reply-To eller References (ett autosvar på en kopia
    # bär det). Slingskyddet läser det i stället för From-raden.
    snajp_markt: bool = False
    # Mejlet är en leveransrapport om permanent studs (RFC 3464). Synken
    # knyter den till kundens utskick och leveransstoppet räknar den
    # (email_pipeline/studs.py). Sparas inte på mejlraden.
    studs: "Studs | None" = None
