"""What is open to somebody who has no account yet: the plans, and the sign-up.

🔴 THIS PRODUCT DOES NOT CREATE ITS OWN ACCOUNTS: the console (Alice) does, because it
holds the plan, the licence and the billing. The product owner, 28-29 Sept 2026: every
Le Comptoir has a sign-up with a plan and a public pricing page, as on Immo, and « seules
les offres catalogues sont publiques ». The prospect CHOOSES a catalogue plan here; Alice
runs the double opt-in (a confirmation e-mail, then the account and its credentials).
A management company running several vehicles for clients is quoted instead: no plan is
sent, an operator answers. Same contract, same answers as Le Comptoir RH, the reference.

⚠️ THE ANSWER IS ALICE'S, NOT A FIXED SENTENCE: `confirmation_sent`, `account_exists`
(with the sign-in and subscription addresses) or `received`. The screen says which.

⚠️ AND IF ALICE IS NOT CONFIGURED OR FAILS, WE SAY SO (503). A request swallowed in
silence is worse than a refusal: the prospect believes they have been heard.

⚠️ THE BILLED UNIT IS THE INVESTOR: Alice's `managed_limit` is a number of investors here
(`investor_limit`), never a number of funds or vehicles.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from app.api.v1 import terms as terms_api
from app.api.v1.audience import ArrivalIn, audience_refused
from app.core import account_kind, audit
from app.core.i18n import current_lang, french_colons, pick
from app.core.landlord_kind_values import COMPANY, PERSON
from app.core.visitor_window import VisitorWindow
from app.models.user import MANAGER
from app.services import alice_client, platform_contact
from app.services.platform_contact import OR_WRITE, WRITE

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/contact", summary="The platform's contact address")
async def contact() -> dict:
    """The address the public pages give a visitor to write to, held in Alice
    (Communication screen, tab Alice); empty when none is known: say no address."""
    return {"contact_email": await platform_contact.contact_email()}


#: What the console will see in « Demandes », so as to know where the prospect comes from.
_SOURCE = "invest_login"

#: 🔴 WHO IS ASKING, IN TWO QUESTIONS. A club or a fund managing its own money takes a
#: catalogue plan; a management company running several vehicles for clients is quoted.
#: The words are the ones this product already stores for the account (`account_kind`).
SINGLE_FUND = account_kind.SINGLE_FUND
MANAGEMENT_COMPANY = account_kind.MANAGEMENT_COMPANY
PROFILES: tuple[str, ...] = (SINGLE_FUND, MANAGEMENT_COMPANY)

#: The account is opened for a natural person or for a company: the console's own two
#: words (`owner_kind`), which are also the ones this product stores on an investor.
REQUESTER_KINDS: tuple[str, ...] = (PERSON, COMPANY)


def _profile_sentence(profile: str) -> str:
    """What the console reads first in the request. French: it is the operators' language,
    and the console files it as it is."""
    if profile == MANAGEMENT_COMPANY:
        return "Société de gestion : gère plusieurs véhicules pour des clients."
    return "Un club ou un fonds."


class SignupTerms(BaseModel):
    """The versions the form's boxes showed, ticked; None for a box that was not there."""

    cgu: str | None = Field(default=None, max_length=20)
    cgv: str | None = Field(default=None, max_length=20)
    #: The data processing agreement, ticked beside the terms of sale.
    dpa: str | None = Field(default=None, max_length=20)
    #: The language the texts were read in: the form's.
    language: str = Field(default="fr", max_length=5)


#: 🔴 A SIGN-UP OPENS A MANAGER'S ACCOUNT: the terms of use asked are those of the fund's
#: management, under Alice's word for it, and the account is filed under the same word.
SIGNUP_AUDIENCE = terms_api.AUDIENCES[MANAGER]


class AccessRequest(BaseModel):
    #: A person gives a first name and a last name; a company, its name and number. The
    #: account's name is built from them (`holder_name`), never typed a second time.
    first_name: str = Field(default="", max_length=75)
    last_name: str = Field(default="", max_length=75)
    email: EmailStr
    profile: str = Field(default=SINGLE_FUND, max_length=30)
    requester_kind: str = Field(default=PERSON, max_length=10)
    company: str = Field(default="", max_length=200)
    company_number: str = Field(default="", max_length=50)
    phone: str = Field(default="", max_length=40)
    message: str = Field(default="", max_length=2000)
    #: The catalogue plan chosen; None for a quotation.
    plan_id: str | None = Field(default=None, max_length=64)
    #: The address the invoice is sent to.
    street: str = Field(default="", max_length=300)
    zip_code: str = Field(default="", max_length=20)
    city: str = Field(default="", max_length=120)
    region: str = Field(default="", max_length=120)
    #: The country's ISO code (or its name): France by default.
    country: str = Field(default="FR", max_length=60)
    #: The terms ticked. Alice refuses a sign-up that did not tick a published text.
    terms: SignupTerms | None = None
    #: Where the person first came from (the audience's funnel, chantier A4 of 5 Dec 2026):
    #: None when they asked not to be followed, the page then sends nothing.
    acquisition: ArrivalIn | None = None


#: The request left and the console did not answer in time: it may well be filed. Not
#: Alice's word: this product's, said when it gave up waiting.
NOT_ANSWERED = "not_answered"


class Outcome(BaseModel):
    #: Alice's word: `confirmation_sent`, `confirmation_not_sent` (filed, but the
    #: confirmation e-mail could not leave), `account_exists`, `account_created`,
    #: `received`; or `not_answered`, this product's own.
    status: str = "received"
    message: str
    login_url: str | None = None
    subscription_url: str | None = None


class PublicPlan(BaseModel):
    id: str
    name: str
    description: str | None = None
    #: The most investors the plan covers; None: no ceiling.
    investor_limit: int | None = None
    monthly_price: float = 0
    overage_price: float = 0
    tva_rate: float = 20
    #: The VAT rate Alice bills on it (percent), her answer relayed: 0 under the franchise
    #: (CGI art. 293 B), None from an older Alice. The screens say the tax beside a price
    #: only when it is positive (the owner, 10 Nov 2026).
    vat_rate: float | None = None
    prices: dict[str, float] | None = None
    billable_currencies: list[str] = []
    #: A quotation: no price shown, the request goes to an operator.
    sur_devis: bool = False
    #: Whether the sign-up writes « Démo gratuite incluse » under this plan. ALICE DECIDES
    #: (`plan_catalog.includes_free_demo`), this relay passes her answer on: the rule was
    #: written thirteen times in the nine fronts, in three spellings (1 Oct 2026).
    free_demo: bool = False


def holder_name(data: AccessRequest, company: str) -> str:
    """Whose name the account bears: the company's, or the person's « Prénom Nom »."""
    if data.requester_kind == COMPANY:
        return company
    return f"{data.first_name.strip()} {data.last_name.strip()}".strip()


def _terms_given(
    data: AccessRequest, quoted: bool, ip: str | None, user_agent: str | None
) -> dict:
    """What the boxes showed and the person ticked, with the proof of who ticked them.

    🔴 THE ADDRESS AND THE BROWSER ARE THE PERSON'S, read from the request this product
    received: Alice is called server to server. She keeps the tick and writes the
    acceptance when the account is born, after the e-mail confirmation.

    ⚠️ NO TERMS OF SALE ON A QUOTATION: it takes no licence, and a box ticked there by an
    old page must not travel as an acceptance of a sale nobody made. Nor the data
    processing agreement: it is the subscriber's, on the same path.
    """
    ticked = data.terms or SignupTerms(language=current_lang())
    return {
        "language": ticked.language,
        "audience": SIGNUP_AUDIENCE,
        "account_kind": SIGNUP_AUDIENCE,
        "cgu": ticked.cgu or None,
        "cgv": None if quoted else (ticked.cgv or None),
        "dpa": None if quoted else (ticked.dpa or None),
        "ip": ip,
        "user_agent": user_agent,
    }


def lead_payload(
    data: AccessRequest,
    company: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
    acquisition: dict | None = None,
) -> dict:
    """What the console receives: its own words for the notions it already knows.

    ⚠️ `quote_only` FOR A MANAGEMENT COMPANY, and never a plan with it: a catalogue plan
    sent along would open an account at a catalogue price for several vehicles.
    """
    message = _profile_sentence(data.profile)
    if data.message.strip():
        message = f"{message} {data.message.strip()}"
    quoted = data.profile == MANAGEMENT_COMPANY
    payload = {
        "terms": _terms_given(data, quoted, ip, user_agent),
        # 🔴 A SIGN-UP, SAID AS SUCH: the console then applies the common rule (names,
        # company number checked against the register, phone, whole address) -- the rule
        # lives there, for every product, and not here.
        "kind": "signup",
        "first_name": data.first_name.strip() or None,
        "last_name": data.last_name.strip() or None,
        "full_name": holder_name(data, company),
        "email": str(data.email).strip().lower(),
        "phone": data.phone.strip() or None,
        "company": company or None,
        "message": message,
        "source": _SOURCE,
        "product": alice_client.PRODUCT,
        "quote_only": quoted,
        "owner_kind": data.requester_kind,
        "owner_account_name": holder_name(data, company),
        "owner_company": company or None,
        "owner_company_number": data.company_number.strip() or None,
        "plan_id": None if quoted else (data.plan_id or None),
        "street": data.street.strip() or None,
        "zip_code": data.zip_code.strip() or None,
        "city": data.city.strip() or None,
        "region": data.region.strip() or None,
        "country": data.country.strip() or "FR",
    }
    # Where the person came from, for the console's funnel (which source brings paying
    # subscribers): only when it was measured, never under Do Not Track (the caller).
    if acquisition is not None:
        payload["acquisition"] = acquisition
    return payload


#: At most this many sign-ups a minute from one visitor: a form open to the internet is
#: filled by robots too, and each one would send a confirmation e-mail.
SIGNUPS_PER_MINUTE = 5
_window = VisitorWindow(SIGNUPS_PER_MINUTE)


def rate_limited(request: Request) -> None:
    """Refuse the sixth sign-up of a minute from the same visitor (429)."""
    if not _window.admit(request):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            pick(
                "Trop de demandes d'un coup : réessayez dans une minute.",
                "Too many requests at once: try again in a minute.",
            ),
        )


def _plan_of(row: dict) -> PublicPlan | None:
    try:
        return PublicPlan(
            id=str(row["id"]),
            name=row.get("name") or "",
            description=row.get("description"),
            investor_limit=row.get("managed_limit"),
            monthly_price=float(row.get("monthly_price") or 0),
            overage_price=float(row.get("overage_price") or 0),
            tva_rate=float(row.get("tva_rate") or 20),
            vat_rate=row.get("vat_rate"),
            prices=row.get("prices") or None,
            billable_currencies=row.get("billable_currencies") or [],
            sur_devis=bool(row.get("sur_devis") or row.get("quote_only")),
            free_demo=bool(row.get("free_demo", False)),
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


@router.get("/plans", response_model=list[PublicPlan])
async def plans() -> list[PublicPlan]:
    """The plans of Le Comptoir Invest, as Alice sells them. Empty when the console cannot
    be reached: the page then says so and still offers the request."""
    rows = await alice_client.public_plans()
    found = [_plan_of(row) for row in rows if isinstance(row, dict)]
    return [plan for plan in found if plan is not None]


def _own_sentence(word: str) -> str:
    """This product's sentence for each of the console's answers, in the reader's language."""
    if word == "confirmation_sent":
        return pick(
            "Un e-mail de confirmation vient de partir : cliquez sur le lien qu'il contient "
            "pour activer votre compte. Vos accès vous seront envoyés ensuite.",
            "A confirmation e-mail is on its way: click the link it contains to activate "
            "your account. Your access will be sent to you next.",
        )
    if word == "confirmation_not_sent":
        return pick(
            "Votre demande est enregistrée, mais l'e-mail de confirmation n'a pas pu partir. "
            "Réessayez dans quelques minutes" + OR_WRITE,
            "Your request is recorded, but the confirmation e-mail could not be sent. Try "
            "again in a few minutes" + OR_WRITE,
        )
    if word == NOT_ANSWERED:
        return pick(
            "Votre demande est partie, mais la réponse a tardé : si un e-mail de confirmation "
            "vous parvient dans quelques minutes, elle est bien enregistrée. Sinon, réessayez"
            + OR_WRITE,
            "Your request was sent, but the answer was late: if a confirmation e-mail reaches "
            "you within a few minutes, it is recorded. Otherwise, try again" + OR_WRITE,
        )
    if word == "account_exists":
        return pick(
            "Un compte Le Comptoir Invest existe déjà avec cette adresse.",
            "A Le Comptoir Invest account already exists with this address.",
        )
    if word == "account_created":
        return pick(
            "Votre compte est créé : vos identifiants vous sont envoyés par e-mail.",
            "Your account is created: your credentials are being sent to you by e-mail.",
        )
    return pick(
        "Votre demande est enregistrée. Nous revenons vers vous très vite.",
        "Your request is recorded. We will get back to you very soon.",
    )


_KNOWN_ANSWERS = (
    "confirmation_sent",
    "confirmation_not_sent",
    "account_exists",
    "account_created",
    "received",
)


@router.post(
    "/access-request", response_model=Outcome, status_code=status.HTTP_201_CREATED
)
async def access_request(
    data: AccessRequest,
    request: Request,
    response: Response,
    _: None = Depends(rate_limited),
) -> Outcome:
    """Files a sign-up with the console: with a catalogue plan, Alice sends the
    confirmation e-mail and creates the account; without one, an operator answers."""
    if not alice_client.console_configured():
        # ⚠️ 503 AND NOT 500: an incomplete installation, not a breakdown, and the
        # difference changes what the reader must do.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            await platform_contact.said(
                pick(
                    "Les demandes d'accès ne sont pas configurées sur cette installation. "
                    + WRITE,
                    "Access requests are not configured on this installation. " + WRITE,
                )
            ),
        )
    if data.profile not in PROFILES or data.requester_kind not in REQUESTER_KINDS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            pick("Précisez qui demande l'accès.", "Say who is asking for access."),
        )
    payload = lead_payload(
        data,
        data.company.strip(),
        ip=audit.client_address(request),
        user_agent=request.headers.get("user-agent"),
        # 🔴 NOT UNDER DO NOT TRACK OR GLOBAL PRIVACY CONTROL: the page sends nothing
        # then, and the server reads the rule again (`audience.py`).
        acquisition=(
            None
            if data.acquisition is None or audience_refused(request)
            else data.acquisition.model_dump()
        ),
    )
    try:
        said = await alice_client.file_lead(payload)
    except alice_client.SignupRefused as refused:
        # The console's own sentence (« Indiquez votre prénom et votre nom. »): it is what
        # the person must correct, said once, for every product. A 409 stays a 409: the
        # page showed terms that changed while it was filled, and must be reloaded.
        raise HTTPException(refused.status, str(refused)) from None
    except alice_client.SignupNotAnswered:
        # ⚠️ NOT A REFUSAL: said as an outcome (202, « accepted, not confirmed »), in the
        # warning tone of the screen, never in its red error box.
        response.status_code = status.HTTP_202_ACCEPTED
        return Outcome(
            status=NOT_ANSWERED,
            message=await platform_contact.said(_own_sentence(NOT_ANSWERED)),
        )
    except alice_client.AliceUnavailable as failed:
        # ⚠️ WE DO NOT PRETEND: the request exists nowhere if the call failed.
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            await platform_contact.said(str(failed)),
        ) from None

    word = str(said.get("status") or "received")
    theirs = said.get("message")
    # ⚠️ THE CONSOLE WRITES IN FRENCH ONLY. A French reader gets its sentence as it is; any
    # other reader gets this product's own for a known answer, not a French paragraph.
    if (
        isinstance(theirs, str)
        and theirs.strip()
        and (current_lang() == "fr" or word not in _KNOWN_ANSWERS)
    ):
        message = french_colons(theirs.strip())
    else:
        message = await platform_contact.said(_own_sentence(word))
    return Outcome(
        status=word,
        message=message,
        login_url=said.get("login_url"),
        subscription_url=said.get("subscription_url"),
    )


@router.get("/terms")
async def signup_terms(
    kind: str = Query(max_length=3),
    language: str = Query(default="fr", max_length=5),
) -> dict:
    """The text the sign-up form asks a newcomer to tick: the latest PUBLISHED version.

    404: nothing is published, so the form shows no box. 🔴 503 when Alice is silent, and
    the form then refuses to send: a sign-up that cannot record its acceptance must not go
    through (FAIL CLOSED, the other half of `api/v1/terms.py`).

    ⚠️ THE TERMS OF SALE AND THE DATA PROCESSING AGREEMENT ARE ONE TEXT FOR EVERY ACCOUNT
    (`all`), exactly the scope Alice checks a sign-up's tick against; the terms of use are
    the management's.

    🔴 AND THE PRIVACY NOTICE (`prv`, the owner, 1 Nov 2026), for the public page « Privacy
    and legal notice »: the text IN FORCE, one for every kind of account, accepted by
    nobody. 404 while Alice has published none, 503 when she is silent.
    """
    if kind == terms_api.PRIVACY:
        return await terms_api.relay_text(
            kind, language=language, audience=terms_api.EVERYONE
        )
    terms_api.known_kind(kind)
    return await terms_api.relay_text(
        kind,
        language=language,
        audience=terms_api.EVERYONE
        if kind in terms_api.SUBSCRIBER_KINDS
        else SIGNUP_AUDIENCE,
        newcomer=True,
    )


@router.get("/terms/subprocessors")
async def signup_subprocessors() -> dict:
    """The sub-processors the data processing agreement authorises: shown under its text.

    Public, as at Alice's: a client reads who will hold its investors' data BEFORE it
    accepts. 503 when Alice is silent (`terms.relay_subprocessors`).
    """
    return await terms_api.relay_subprocessors()
