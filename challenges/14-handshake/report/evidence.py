"""Creates the authorities and certificates of six services and the matching answers from a seed.

The same seed always gives the same services, serial numbers and keys. The dates
depend on the current time, so that exactly one certificate has expired.
"""
import random
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

DOMAIN = "heronpost.example"
SERVICES = ["counter", "letters", "parcels", "stamps", "tracking", "www"]
OLD_NAMES = ["{}.heron-post.example", "{}.old.heronpost.example", "{}-new.heronpost.example", "{}2.heronpost.example"]


class Issuer:
    """Creates certificates. Keys come from the seed, so a restart of report does not invalidate the running servers."""

    def __init__(self, rng, now):
        self.rng, self.now = rng, now

    def time(self, days):
        return self.now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
            days=days, seconds=self.rng.randrange(86400))

    def issue(self, name, first_day, last_day, parent=None, hosts=None):
        """Returns (certificate, key). Without a parent, the certificate signs itself. Without hosts, it is an authority."""
        key = ec.derive_private_key(self.rng.getrandbits(250) + 1, ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Heron Post"),
                             x509.NameAttribute(NameOID.COMMON_NAME, name)])
        issuer, signer = (parent[0].subject, parent[1]) if parent else (subject, key)
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(self.rng.randrange(0x10 << 120, 0x80 << 120))
            .not_valid_before(self.time(first_day))
            .not_valid_after(self.time(last_day))
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False)
            .add_extension(x509.BasicConstraints(ca=not hosts, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(
                digital_signature=bool(hosts), key_cert_sign=not hosts, crl_sign=not hosts, content_commitment=False,
                key_encipherment=False, data_encipherment=False, key_agreement=False, encipher_only=False,
                decipher_only=False), critical=True)
        )
        if hosts:
            builder = (
                builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(host) for host in hosts]), critical=False))
        return builder.sign(signer, hashes.SHA256(), ecdsa_deterministic=True), key


def pem(certificate):
    return certificate.public_bytes(serialization.Encoding.PEM).decode()


def key_pem(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


def create(seed, now=None):
    """Returns (files, answers)."""
    rng = random.Random(f"handshake:{seed}")
    issuer = Issuer(rng, now or datetime.now(timezone.utc))

    root = issuer.issue("Heron Post Root CA G2", -1500, 5800)
    first = issuer.issue("Heron Post Issuing CA 1", -1450, 2200, root)
    second = issuer.issue("Heron Post Issuing CA 2", -1440, 2210, root)
    other_root = issuer.issue("Heron Post Root CA G1", -3400, 3900)
    other = issuer.issue("Heron Post Issuing CA 3", -1430, 2220, other_root)

    # Every faulty service has exactly one fault.
    expired, renamed, incomplete, foreign, *fine = rng.sample(SERVICES, 6)
    parents = {name: rng.choice([first, second]) for name in SERVICES}
    parents[fine[0]] = parents[incomplete]  # so another service sends the missing certificate
    parents[foreign] = other

    # Harmless certificates whose common name is not the name of the service
    wildcard, shared = rng.sample([name for name in SERVICES if name != renamed], 2)
    # One certificate ends last, another one has the longest period.
    latest, longest_period = rng.sample([name for name in SERVICES if name != expired], 2)

    files = {
        "evidence/root-ca.pem": pem(root[0]),
        "evidence/services.txt": "".join(f"{name}.{DOMAIN}:443\n" for name in SERVICES),
    }
    serials = {}
    for name in SERVICES:
        host = f"{name}.{DOMAIN}"
        common_name, hosts = host, [host]
        if name == renamed:
            common_name = rng.choice(OLD_NAMES).format(name)
            hosts = [common_name]
        elif name == wildcard:
            common_name, hosts = f"*.{DOMAIN}", [f"*.{DOMAIN}", DOMAIN]
        elif name == shared:
            others = rng.sample([other for other in SERVICES if other not in (name, renamed)], 2)
            common_name = DOMAIN
            hosts = [DOMAIN] + sorted([host] + [f"{other}.{DOMAIN}" for other in others])

        days = (-rng.randint(30, 200), rng.randint(450, 600))
        if name == expired:
            days = (-rng.randint(370, 390), -rng.randint(3, 25))
        elif name == latest:
            days = (-rng.randint(2, 20), rng.randint(790, 820))
        elif name == longest_period:
            days = (-rng.randint(250, 300), rng.randint(700, 730))

        certificate, key = issuer.issue(common_name, *days, parents[name], hosts)
        serials[name] = f"{certificate.serial_number:X}"
        chain = [certificate] if name == incomplete else [certificate, parents[name][0]]
        files[f"tls/{name}.pem"] = "".join(map(pem, chain))
        files[f"tls/{name}.key"] = key_pem(key)

    answers = {
        "expired": f"{expired}.{DOMAIN}",
        "name": f"{renamed}.{DOMAIN}",
        "chain": f"{incomplete}.{DOMAIN}",
        "authority": f"{foreign}.{DOMAIN}",
        "serial": serials[latest],
    }
    return files, answers
