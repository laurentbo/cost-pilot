"""The Pydantic schemas the model calls fill, and the prompts that constrain them.

Extraction and analysis are model decisions, so the schemas carry the traceability rules the
quality bar asks for: every extracted item keeps its source email, every recommendation names
inventory ids and derives its savings from the inventory's own amounts.
"""

from pydantic import BaseModel, Field

EXTRACTION_MODEL = "mistral-small-latest"
ANALYSIS_MODEL = "mistral-medium-latest"

SCOPES = ("pro", "perso", "unknown")
PERIODICITIES = ("weekly", "monthly", "quarterly", "yearly", "one_shot", "unknown")


class ExtractedSubscription(BaseModel):
    """One recurring paid service found in an email."""

    vendor: str = Field(description="The company charging, as written in the email")
    service_name: str = Field(description="The product or plan name, as written in the email")
    category: str = Field(
        default="other",
        description="One of: saas, streaming, telecom, energy, insurance, transport, housing, food, other",
    )
    scope: str = Field(default="unknown", description="pro, perso, or unknown when the email does not say")
    amount_cents: int = Field(default=0, description="The charged amount in cents of the currency")
    currency: str = Field(default="EUR")
    periodicity: str = Field(
        default="unknown",
        description="weekly, monthly, quarterly, yearly, one_shot, or unknown",
    )
    next_renewal_date: str | None = Field(default=None, description="The next renewal or billing date, YYYY-MM-DD, when the email states one")
    is_recurring: bool = Field(default=True, description="False for a one-time purchase or a confirmation with no charge")


class ExtractedCredit(BaseModel):
    """One loan or prepaid balance mentioned in an email."""

    kind: str = Field(description="loan for borrowed money, prepaid for a credited balance")
    name: str = Field(description="What the credit is called in the email")
    provider: str = Field(default="", description="The bank or service holding it")
    scope: str = Field(default="unknown", description="pro, perso, or unknown")
    initial_amount_cents: int | None = Field(default=None, description="A loan's borrowed amount, in cents")
    remaining_principal_cents: int | None = Field(default=None, description="A loan's capital restant, in cents")
    monthly_payment_cents: int | None = Field(default=None, description="A loan's monthly payment, in cents")
    interest_rate: float | None = Field(default=None, description="A loan's annual rate, in percent, e.g. 3.9")
    balance_cents: int | None = Field(default=None, description="A prepaid balance's remaining amount, in cents")
    used_cents: int | None = Field(default=None, description="A prepaid balance's consumed amount, in cents")


class ExtractionResult(BaseModel):
    """Everything one email yields; an empty list is a valid answer."""

    subscriptions: list[ExtractedSubscription] = Field(default_factory=list)
    credits: list[ExtractedCredit] = Field(default_factory=list)


class ProposedRecommendation(BaseModel):
    """One optimization, tied to inventory rows that exist."""

    target_id: str = Field(description="The id of the subscription or credit this is about")
    related_ids: list[str] = Field(
        default_factory=list,
        description="Other inventory ids the same action covers, e.g. the duplicates to merge",
    )
    action: str = Field(description="One of: cancel, downgrade, switch, consolidate, renegotiate, use_up")
    title: str = Field(max_length=120, description="The action in a few words, in French")
    rationale: str = Field(description="Why, citing the amounts the inventory rows carry, in French")
    estimated_savings_cents: int = Field(
        default=0,
        description="Yearly savings in cents, computed from the inventory's amounts, never invented",
    )
    confidence: str = Field(default="medium", description="high, medium, or low")


class AnalysisResult(BaseModel):
    """The analysis of one inventory: the recommendations, nothing else."""

    recommendations: list[ProposedRecommendation] = Field(default_factory=list)


EXTRACTION_PROMPT = """Tu extrais les abonnements et crédits mentionnés dans un email, pour un outil \
de pilotage des dépenses récurrentes (pro et perso).

Règles :
- Ne retiens que ce qui est dans l'email : aucun montant ni date inventé.
- Un email de facture, de renouvellement, de confirmation d'abonnement ou d'échéance de crédit \
qualifie ; une newsletter, une publicité ou une correspondence sans engagement financier ne \
qualifie pas.
- Montants en centimes (10,99 € = 1099). Périodicité déduite du texte (« mensuel », « par an », \
« annuel »...), jamais devinée.
- Une facture ponctuelle sans engagement récurrent est un abonnement `is_recurring=false` avec \
`periodicity=one_shot`, ou rien du tout si elle ne renseigne rien de durable.
- Le champ `scope` : « pro » si l'email vient d'un contexte professionnel, « perso » sinon ; \
« unknown » seulement si rien ne permet de trancher.

Rends un JSON conforme au schéma ; listes vides si l'email ne contient rien d'exploitable."""

ANALYSIS_PROMPT = """Tu es un analyste de coûts. Voici l'inventaire complet des abonnements et \
crédits d'une personne (pro et perso), avec pour chacun : id, fournisseur, service, catégorie, \
montant, périodicité, périmètre (pro/perso), statut, dates.

Ta mission : trouver TOUTES les optimisations crédibles, dans le but de rationaliser (« ne plus \
en avoir partout »). Couvre : les doublons et chevauchements (deux outils qui font la même \
chose), les abonnements probablement inutilisés (aucun renouvellement récent, statut douteux), \
les offres équivalentes moins chères (alternative connue du même type), les regroupements \
plusieurs lignes d'un même fournisseur ou d'un même besoin, et les crédits à optimiser \
(rachat, remboursement anticipé, solde prépayé dormant à utiliser).

Règles impératives :
- Chaque recommandation cite des `target_id` qui existent dans l'inventaire : aucune cible inventée.
- `estimated_savings_cents` est calculé à partir des montants de l'inventaire : un doublon \
supprimé économise son montant annualisé ; une offre moins chère économise la différence. \
Si tu ne peux pas le calculer depuis l'inventaire, mets 0 et explique dans `rationale`.
- `action` est dans la liste autorisée ; `title` et `rationale` sont en français, précis et \
courts ; le `rationale` cite les montants concernés.
- Une estimation incertaine a `confidence: low`. Aucune recommandation sans raison valable : \
mieux vaut une liste courte et juste.
- Ne propose jamais de résilier un crédit en cours sans l'expliquer comme un rachat ou un \
remboursement anticipé.

Rends un JSON conforme au schéma."""


def analysis_user_message(inventory: str) -> str:
    return f"{inventory}\n\nAnalyse cet inventaire et rends les recommandations."
