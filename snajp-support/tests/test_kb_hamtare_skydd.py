"""Hämtarens skydd efter granskningen 2026-12-05 (P7, rättning 2.6 och 2.7).

2.6 DNS-ombindning: kontrollen slog upp värdnamnet, och httpx slog sedan upp
det en gång till när den anslöt. En namnserver som svarar publikt första
gången och internt andra gången fick oss att hämta den interna tjänsten.
Hämtaren slår nu upp EN gång, prövar varje adress och ansluter till just den
prövade adressen, med värdnamnet i Host-huvudet och i TLS (SNI och
certifikatkontroll). Samma för varje steg i en omdirigering.

2.7 Tidsgränsen gällde varje läsning, inte hela sidan: en sida som droppar en
byte i sekunden hölls öppen så länge servern ville. Nu finns en klocka per
sida och en per hämtning (jobb).

Allt går mot loopback eller en klientstubbe. Ingenting lämnar maskinen.
"""

from __future__ import annotations

import datetime as dt
import http.server
import socket
import ssl
import threading
import time

import pytest

from app import kb_skanning as ks

PUBLIK = "93.184.216.34"


def _uppslag(monkeypatch, svar: dict[str, list[list[str]]]) -> list[str]:
    """Stubbar socket.getaddrinfo. `svar[värd]` är en lista av svar, ett per
    uppslagning; det sista upprepas. Lämnar listan över uppslagna värdar."""
    riktig = socket.getaddrinfo
    gjorda: list[str] = []

    def falsk(host, port, *a, **k):
        if host in svar:
            gjorda.append(host)
            nr = min(gjorda.count(host), len(svar[host])) - 1
            return [
                (socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 0))
                for ip in svar[host][nr]
            ]
        return riktig(host, port, *a, **k)

    monkeypatch.setattr(socket, "getaddrinfo", falsk)
    return gjorda


class _Svar:
    def __init__(self, url: str, *, location: str | None = None, kropp: bytes = b"<html><body><p>hej</p></body></html>"):
        self.url = url
        self.status_code = 302 if location else 200
        self.is_redirect = bool(location)
        self.headers = {"content-type": "text/html; charset=utf-8", **({"location": location} if location else {})}
        self.encoding = "utf-8"
        self._kropp = kropp

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_bytes(self):
        yield self._kropp


class _Klient:
    """Tar emot det hämtaren skickar till httpx, utan att ansluta någonstans."""

    def __init__(self, omdirigeringar: dict[str, str] | None = None):
        self.anrop: list[tuple[str, dict]] = []
        self.omdirigeringar = omdirigeringar or {}

    def stream(self, metod, url, **kw):
        self.anrop.append((str(url), kw))
        vard = (kw.get("headers") or {}).get("host", "")
        return _Svar(str(url), location=self.omdirigeringar.get(vard))


def _hamtare(klient: _Klient) -> ks.PublikHamtare:
    hamtare = ks.PublikHamtare()
    hamtare._klient = klient
    return hamtare


# --- 2.6 En uppslagning, och anslutningen går till den prövade adressen -------


def test_anslutningen_gar_till_den_provade_adressen_med_vardnamnet_i_host_och_tls(monkeypatch):
    gjorda = _uppslag(monkeypatch, {"ombindning-exempel.test": [[PUBLIK], ["127.0.0.1"]]})
    klient = _Klient()
    svar = _hamtare(klient).hamta("https://ombindning-exempel.test/priser?x=1")

    assert gjorda == ["ombindning-exempel.test"], "värden slås upp en gång: det andra svaret (internt) får aldrig frågas efter"
    (url, kw), = klient.anrop
    assert url == f"https://{PUBLIK}/priser?x=1", "anslutningen går till adressen som prövades"
    assert kw["headers"]["host"] == "ombindning-exempel.test"
    assert kw["extensions"]["sni_hostname"] == "ombindning-exempel.test", "certifikatet prövas mot värdnamnet"
    assert svar.url == "https://ombindning-exempel.test/priser?x=1", "svaret bär sidans adress, inte IP-adressen"


def test_en_port_foljer_med_i_bade_adressen_och_host(monkeypatch):
    _uppslag(monkeypatch, {"port-exempel.test": [[PUBLIK]]})
    klient = _Klient()
    _hamtare(klient).hamta("http://port-exempel.test:8080/a")
    (url, kw), = klient.anrop
    assert url == f"http://{PUBLIK}:8080/a" and kw["headers"]["host"] == "port-exempel.test:8080"
    assert "sni_hostname" not in (kw.get("extensions") or {}), "ingen TLS, inget SNI"


def test_ipv6_adressen_skrivs_inom_hakparenteser(monkeypatch):
    _uppslag(monkeypatch, {"sexan-exempel.test": [["2606:2800:220:1:248:1893:25c8:1946"]]})
    klient = _Klient()
    _hamtare(klient).hamta("https://sexan-exempel.test/")
    assert klient.anrop[0][0] == "https://[2606:2800:220:1:248:1893:25c8:1946]/"


def test_en_enda_intern_adress_bland_flera_nekar_hela_varden(monkeypatch):
    _uppslag(monkeypatch, {"blandad-exempel.test": [[PUBLIK, "10.0.0.5"]]})
    klient = _Klient()
    with pytest.raises(ks.HamtningsFel, match="inte publik"):
        _hamtare(klient).hamta("https://blandad-exempel.test/")
    assert klient.anrop == [], "ingenting hämtas"


def test_varje_steg_i_en_omdirigering_slas_upp_en_gang_och_ansluts_till_sin_provade_adress(monkeypatch):
    gjorda = _uppslag(
        monkeypatch,
        {"start-exempel.test": [[PUBLIK], ["127.0.0.1"]], "www.start-exempel.test": [["93.184.216.35"], ["10.0.0.1"]]},
    )
    klient = _Klient({"start-exempel.test": "https://www.start-exempel.test/hem"})
    svar = _hamtare(klient).hamta("https://start-exempel.test/")
    assert gjorda == ["start-exempel.test", "www.start-exempel.test"]
    assert [url for url, _ in klient.anrop] == [f"https://{PUBLIK}/", "https://93.184.216.35/hem"]
    assert klient.anrop[1][1]["extensions"]["sni_hostname"] == "www.start-exempel.test"
    assert svar.url == "https://www.start-exempel.test/hem"


def test_en_omdirigering_till_ett_namn_som_loser_upp_internt_foljs_inte(monkeypatch):
    _uppslag(monkeypatch, {"start-exempel.test": [[PUBLIK]], "intern-exempel.test": [["169.254.169.254"]]})
    klient = _Klient({"start-exempel.test": "http://intern-exempel.test/latest/meta-data"})
    with pytest.raises(ks.HamtningsFel, match="inte publik"):
        _hamtare(klient).hamta("https://start-exempel.test/")
    assert len(klient.anrop) == 1


def test_en_ip_adress_i_adressen_provas_som_den_star(monkeypatch):
    klient = _Klient()
    with pytest.raises(ks.HamtningsFel, match="inte publik"):
        _hamtare(klient).hamta("http://127.0.0.1:8000/")
    _hamtare(klient).hamta(f"http://{PUBLIK}/a")
    (url, kw), = klient.anrop
    assert url == f"http://{PUBLIK}/a" and "sni_hostname" not in (kw.get("extensions") or {})


@pytest.mark.parametrize(
    "vard",
    ["127.0.0.1", "localhost", "10.0.0.5", "169.254.169.254", "192.168.1.1", "[::1]", "[::ffff:127.0.0.1]",
     "100.64.0.1", "0.0.0.0", "[fd00::1]", "[fe80::1]", "2130706433", "0x7f.1", "127.1"],
)
def test_interna_adresser_i_alla_skrivsatt_nekas(vard):
    assert ks.ar_publik_vard(f"http://{vard}/") is False


def test_en_publik_adress_ar_publik_utan_uppslagning():
    assert ks.ar_publik_vard(f"http://{PUBLIK}") is True


# --- Samma sak mot en riktig server på loopback --------------------------------


class _Loopback(ks.PublikHamtare):
    """Hämtaren som den är, men loopback räknas som tillåten. Bara så går den
    riktiga httpx-vägen att prova utan att lämna maskinen."""

    def _far_anslutas(self, adress: str) -> bool:
        return True


class _Server:
    def __init__(self, hanterare, vard: str = "127.0.0.1", port: int = 0, tls: ssl.SSLContext | None = None):
        self.httpd = http.server.ThreadingHTTPServer((vard, port), hanterare)
        if tls is not None:
            self.httpd.socket = tls.wrap_socket(self.httpd.socket, server_side=True)
        self.port = self.httpd.server_address[1]
        self.trad = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.trad.start()
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()


def _sida(text: str, sedda: list[str]):
    class Hanterare(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            sedda.append(self.headers.get("host", ""))
            kropp = f"<html><body><h1>{text}</h1></body></html>".encode()
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.send_header("content-length", str(len(kropp)))
            self.end_headers()
            self.wfile.write(kropp)

        def log_message(self, *a):
            pass

    return Hanterare


def test_ombindning_mot_riktiga_servrar_den_forsta_adressen_ar_den_som_hamtas(monkeypatch):
    """Första uppslagningen ger 127.0.0.1 (den prövade), den andra 127.0.0.2.
    Före rättningen slog httpx upp namnet själv och hämtade från den andra."""
    sedda_a: list[str] = []
    sedda_b: list[str] = []
    with _Server(_sida("PROVAD", sedda_a)) as a:
        try:
            b = _Server(_sida("OMBUNDEN", sedda_b), vard="127.0.0.2", port=a.port)
        except OSError:
            pytest.skip("127.0.0.2 går inte att binda på den här maskinen")
        with b:
            gjorda = _uppslag(monkeypatch, {"ombindning-exempel.test": [["127.0.0.1"], ["127.0.0.2"]]})
            svar = _Loopback().hamta(f"http://ombindning-exempel.test:{a.port}/")
    assert "PROVAD" in svar.text and "OMBUNDEN" not in svar.text
    assert gjorda == ["ombindning-exempel.test"] and sedda_b == []
    assert sedda_a == [f"ombindning-exempel.test:{a.port}"], "servern får värdnamnet i Host, inte IP-adressen"


def _certifikat(tmp_path, namn: str) -> tuple[str, str]:
    """Ett självsignerat certifikat för `namn`, som filer (cert, nyckel)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    nyckel = ec.generate_private_key(ec.SECP256R1())
    subjekt = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, namn)])
    nu = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subjekt)
        .issuer_name(subjekt)
        .public_key(nyckel.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(nu - dt.timedelta(minutes=5))
        .not_valid_after(nu + dt.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(namn)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(nyckel, hashes.SHA256())
    )
    certfil = tmp_path / f"{namn}.pem"
    nyckelfil = tmp_path / f"{namn}.key"
    certfil.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    nyckelfil.write_bytes(
        nyckel.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    return str(certfil), str(nyckelfil)


@pytest.mark.parametrize(("certnamn", "ska_ga"), [("pinnad-exempel.test", True), ("annan-exempel.test", False)])
def test_tls_certifikatet_provas_mot_vardnamnet_fast_anslutningen_gar_till_ip_adressen(
    monkeypatch, tmp_path, certnamn, ska_ga
):
    """Anslutningen går till 127.0.0.1, men SNI och certifikatkontrollen gäller
    värdnamnet. Ett certifikat för ett annat namn fäller hämtningen."""
    certfil, nyckelfil = _certifikat(tmp_path, certnamn)
    server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_tls.load_cert_chain(certfil, nyckelfil)
    sni: list[str | None] = []
    server_tls.sni_callback = lambda sock, namn, ctx: sni.append(namn)
    klient_tls = ssl.create_default_context(cafile=certfil)

    class Tls(_Loopback):
        VERIFIERA = klient_tls

    sedda: list[str] = []
    _uppslag(monkeypatch, {"pinnad-exempel.test": [["127.0.0.1"]]})
    with _Server(_sida("OVER TLS", sedda), tls=server_tls) as server:
        if ska_ga:
            svar = Tls().hamta(f"https://pinnad-exempel.test:{server.port}/")
            assert "OVER TLS" in svar.text
            assert sni == ["pinnad-exempel.test"], "SNI bär värdnamnet"
            assert sedda == [f"pinnad-exempel.test:{server.port}"]
        else:
            with pytest.raises(ks.HamtningsFel):
                Tls().hamta(f"https://pinnad-exempel.test:{server.port}/")
            assert sedda == [], "ingen begäran når en server med fel certifikat"


# --- 2.7 Klockan per sida och per hämtning -------------------------------------


class _Dropp(http.server.BaseHTTPRequestHandler):
    """En byte var femte hundradel i tio sekunder: aldrig tyst länge nog för
    läsningens tidsgräns, och aldrig klar."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.end_headers()
        try:
            for _ in range(200):
                self.wfile.write(b"x")
                self.wfile.flush()
                time.sleep(0.05)
        except OSError:
            pass

    def log_message(self, *a):
        pass


def test_en_sida_som_droppar_bytes_bryts_av_sidans_klocka(monkeypatch):
    monkeypatch.setattr(ks, "SIDA_MAX_SEKUNDER", 1.0)
    with _Server(_Dropp) as server:
        start = time.monotonic()
        with pytest.raises(ks.HamtningsFel, match="för lång tid"):
            _Loopback().hamta(f"http://127.0.0.1:{server.port}/")
        tog = time.monotonic() - start
    assert tog < 5.0, f"hämtningen tog {tog:.1f} s"


def test_hamtningens_klocka_stoppar_nasta_sida_och_resten_redovisas():
    class Tidsbunden:
        """Ger startsidan, sedan är hämtningens tid slut."""

        def __init__(self):
            self.hamtade: list[str] = []

        def hamta(self, url: str) -> ks.Svar:
            self.hamtade.append(url)
            if url.endswith("/robots.txt") or url.endswith(".xml"):
                return ks.Svar(404, url, "text/plain", "")
            if len([u for u in self.hamtade if not u.endswith(("robots.txt", ".xml"))]) > 1:
                raise ks.TidenUte("hämtningens tidsgräns är nådd")
            lankar = "".join(f'<a href="/tjanster/{i}">Tjänst {i}</a>' for i in range(5))
            return ks.Svar(200, url, "text/html", f"<html><body><main><p>Start med text nog för en sida.</p>{lankar}</main></body></html>")

    hamtare = Tidsbunden()
    resultat = ks.genomsok("https://klocka-exempel.test", hamtare, max_sidor=10, fordrojning=0.0, sov=lambda s: None, bred=True)
    assert [s.url for s in resultat.sidor] == ["https://klocka-exempel.test"]
    assert len([u for u in hamtare.hamtade if "/tjanster/" in u]) == 1, "efter att tiden gått ut hämtas ingenting mer"
    assert len(resultat.ej_hamtade) == 5, "sidorna som inte hanns med redovisas"
    assert resultat.avbruten == "tid"


def test_hamtaren_bar_hamtningens_klocka():
    hamtare = ks.PublikHamtare(max_sekunder=0.0)
    with pytest.raises(ks.TidenUte):
        hamtare.hamta(f"http://{PUBLIK}/")
