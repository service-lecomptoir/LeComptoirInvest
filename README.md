# Le Comptoir Invest

Un fonds d'investissement : des investisseurs y placent de l'argent, le fonds le déploie
dans des projets, les projets rapportent, les investisseurs sont payés. L'outil n'a qu'un
vrai travail — que ces quatre mouvements se recoupent **toujours**.

> État au 18 août 2026 : **en production sur https://invest.lecomptoir-services.com.**
> Les quatre mouvements existent de bout en bout, l'invariant de trésorerie est vérifié,
> la cascade de distribution est appliquée et gardée. Le contrat `/internal` existe et
> Alice pilote le produit. Toutes les gardes sont exigées par le pipeline **avant** que
> l'image soit construite.
>
> État au 19 août 2026 : **le véhicule est une entité**, et le périmètre par véhicule est
> atteignable depuis les écrans ; **les refus du serveur sont bilingues**.

---

## Les décisions prises, avec leur date

| Décision | Valeur | Pourquoi elle est écrite ici |
|---|---|---|
| Nom | **Le Comptoir Invest** | entre dans le registre d'Alice, les URL et les e-mails : se change mal |
| Nature | **fonds d'abord** ; le prêt est un pont | les instruments ne sont pas symétriques |
| Ordre de remboursement | **le prêt passe avant** | l'ordre usuel, et le seul qui tienne en liquidation |
| Conversion | **prêt → souscription**, jamais l'inverse | voir `instruments.may_convert` |
| Devises | **multi-devises dès la première ligne** | Immo a payé cher son euro codé en dur |
| KYC | **un verdict qui bloque l'argent** | un contrôle qui ne bloque rien est du théâtre |
| Encaissement | **virement seul** | l'analyse est gardée en tête de `treasury_service.py` |
| Nomenclature | **tout en anglais** : code, valeurs stockées, URL | 18 valeurs françaises corrigées le 18 août, avant qu'il y ait des lignes |

---

## Les quatre montants qu'il ne faut jamais confondre

| Montant | Ce que c'est |
|---|---|
| **Engagement** | ce que l'investisseur a promis |
| **Appel de fonds** | ce qu'on lui demande, à une date |
| **Versement** | ce qui est arrivé sur le compte, rapproché du relevé |
| **Distribution** | ce qu'on lui reverse, **scindé capital / revenu** |

Afficher les engagements comme de la trésorerie fait appeler des fonds déjà dépensés. Une
distribution non scindée produit un relevé fiscal faux. **Ces deux erreurs ne se voient
pas : les totaux tombent juste.**

---

## L'invariant

```
trésorerie(devise) = Σ versements(devise)
                   − Σ déploiements(devise)
                   + Σ retours(devise)
                   − Σ distributions(devise)
```

**Une équation par devise, jamais une somme entre elles.** Un total mêlant euros et francs
CFA n'est pas une trésorerie : c'est un nombre qui n'est un solde nulle part, et il aura
l'air juste puisqu'il additionne des montants réels.

---

## 🔴 La cascade, et ce qui la rend utile

Servir les prêteurs d'abord ne décide que du partage de ce qui **est** distribué. Un fonds
peut honorer cet ordre parfaitement et faire défaut le même après-midi. Ce qui protège
réellement le prêteur, c'est la **deuxième** règle :

1. les prêteurs sont servis d'abord, **au prorata entre eux** quand la somme ne suffit pas ;
2. **rien ne va aux souscripteurs tant que la dette n'est pas couverte.**

Et un prêt dont le montant dû n'est pas calculable **bloque tout** : sans réponse à
« les prêteurs sont-ils couverts », personne ne peut être présenté comme payable.

---

## Ce qui existe

### Serveur

| Fichier | Ce qu'il tient |
|---|---|
| `app/core/instruments.py` | les deux instruments, **les deux ordres** (liquidation imposée / distribution contractuelle), la conversion à sens unique |
| `app/core/accrual.py` | **ce qu'un prêteur est dû**, en jours, sur une convention nommée ; ce qui n'est pas calculable est refusé avec un motif ; une répartition qui ne perd pas un centime |
| `app/core/kyc.py` | les quatre états, le verdict qui **bloque l'argent**, la péremption d'une acceptation |
| `app/core/money.py` | `Money` indissociable de sa devise, l'arithmétique qui **refuse** de mélanger |
| `app/core/crypto.py` | chiffrement des IBAN par un **trousseau de clés** (`DATA_ENCRYPTION_KEYS`), et l'**empreinte salée** qui permet de rapprocher sans déchiffrer |
| `app/core/two_factor.py` + `app/services/two_factor_service.py` + `app/api/v1/two_factor.py` | 🔴 **la double authentification** (décision du 2 nov. 2026) : un code TOTP à 6 chiffres après le mot de passe, proposée à tout compte, **recommandée** par un bandeau au gestionnaire et à l'administrateur ; le cœur est le fichier commun d'Alice, recopié à l'identique (empreinte vérifiée, exclu du seul formatage par `ruff.toml`) ; la clé est chiffrée par le trousseau des IBAN et suit sa rotation ; la porte refuse tout jeton qui n'est pas une session (un lien de mot de passe présenté comme jeton ouvrait le compte jusqu'au 3 nov.) ; un téléphone perdu : `scripts/reset_two_factor.py` sur le serveur, jamais une route. Voir `docs/TWO_FACTOR.md` |
| `app/services/reencrypt.py` | le **rechiffrement** de chaque IBAN sur la clé courante, avec aperçu et preuve (voir « Rotation de la clé des données ») |
| `app/core/references.py` | la référence que l'investisseur recopie : alphabet sans ambiguïté, caractère de contrôle, QR EPC |
| `app/core/matching.py` | **à qui appartient ce virement** : quatre indices par ordre de ce qu'ils prouvent, et le refus de deviner |
| `app/services/distribution_service.py` | **la cascade et sa garde**, portée par véhicule |
| `app/models/fund.py` + `app/api/v1/funds.py` | **le véhicule** : ce qui regroupe projets et souscripteurs, et dont ils partagent les conditions ; l'actif net, qui **refuse** de se totaliser quand deux fonds partagent un compte |
| `app/core/i18n.py` | **la langue du lecteur**, décidée par requête et jamais par processus ; `pick(fr, en)` au site d'appel, jamais un catalogue ailleurs |
| `app/core/notices.py` + `app/services/notice_service.py` | **l'avis d'appel et la relance**, écrits dans la langue de l'INVESTISSEUR ; la relance réclame ce qui manque, jamais l'appel entier |
| `app/core/mailer.py` | l'envoi, qui **lève** au lieu de rendre `False` : un avis non parti ne doit jamais s'enregistrer comme parti |
| `app/services/statement_service.py` | le relevé fiscal : l'année du **paiement**, jamais de la décision |
| `app/api/v1/terms.py` + `app/services/alice_client.py` | 🔴 **les conditions générales viennent d'Alice, ce produit n'en garde rien** (ni table, ni colonne, ni copie) : textes, versions, langues et preuves d'acceptation sont chez elle, ce produit les relaie parce que la clé interne n'atteint jamais un navigateur. Les CGU sont acceptées par chaque compte qui se connecte (la plateforme, éditrice, n'en est pas une partie), les CGV par l'abonné seul (`User.holds_the_licence`). L'accord de traitement des données (`dpa`, art. 28 RGPD, décision du 13 oct. 2026 : le client responsable du traitement, Le Comptoir sous-traitant) suit exactement la CGV : même abonné, même porte après elle, même case à la souscription et au changement de formule, même historique dans Mon abonnement ; ses sous-traitants ultérieurs sont relayés par `GET /public/terms/subprocessors` et affichés sous son texte. Une Alice qui ne sert pas encore l'accord (absent du statut, 422 sur le texte) ne fait rien demander. **Alice injoignable : l'existant n'est jamais bloqué, l'inscription l'est**. Décisions du 1er nov. 2026 : les cases des CGV et de l'accord ne se cochent qu'après lecture du texte jusqu'au bout, à l'inscription avec formule et au changement de formule (`TermsCheckbox` `mustRead`, `boxIsRead` : une nouvelle version la reverrouille et la décoche) ; au changement de formule seuls les documents encore dus sont demandés, à l'écran (`stillOwed`) comme au serveur (`terms.is_owed`) : une version déjà acceptée n'est pas redemandée, une nouvelle l'est ; la page publique `/privacy` « Confidentialité et mentions légales » affiche le texte d'Alice `kind = "prv"` (le texte en vigueur, lu par `GET /public/terms?kind=prv`, accepté par personne) puis les sous-traitants ultérieurs, et dit, tant qu'Alice ne l'a pas publié (404), que le texte est en cours de publication ; liens depuis la connexion, l'accueil, la tarification et, depuis le 3 nov. 2026, un petit lien tout en bas du menu latéral (décision du 2 nov. : « sa place n'est pas là », il a quitté le menu du compte) |
| `app/core/firm_scope.py` + `app/api/deps.py` (`mine_or_404`) | 🔴 **l'isolation par société** : chaque requête est filtrée par la société de l'appelant, sans que la route y pense ; et **toute route qui reçoit un identifiant** (chemin, paramètre, corps) charge la ligne par `mine_or_404`, une requête et jamais `Session.get()`, qui répond depuis la mémoire de la session sans que le filtre la voie (29 nov 2026 : mesuré avec les lignes d'une autre société déjà en session, 25 routes sur 29 les rendaient ou écrivaient dessus ; une session neuve les protégeait, mais 8 routes répondaient un 200 vide ou ignoraient l'identifiant étranger au lieu d'un 404). 404 et jamais 403. Garde{NB}: `tests_unit/test_a_route_loads_a_firms_row_only_through_the_loader.py` |
| `app/api/v1/` | 25 routes : connexion, registre, KYC, demandes, conversion, trésorerie, appels, projets, distributions, relevés |
| `alembic/versions/` | **0001** le socle, **0002** les projets. La chaîne va jusqu'à head contre une base vide |
| `tests/` + `tests_unit/` | **99 gardes**, dont la base de test bâtie par les migrations |

### Interface

Vite + React + TypeScript + Tailwind, aux codes des consoles de fonds du marché : bandeau
de KPI, tables denses à chiffres alignés en chasse tabulaire, pastilles d'état sobres,
barre latérale navy. **Deux navigations distinctes** — celle du gestionnaire et celle de
l'investisseur — et non une seule avec des lignes grisées.

| Écran | Ce qu'il montre |
|---|---|
| `Dashboard` | la trésorerie **et la dette qu'elle porte déjà**, par devise |
| `Treasury` | import de relevé, argent non identifié, imputation, appels de fonds |
| `Projects` | déployé, capital rendu, produit, multiple |
| `Distributions` | **la cascade, dessinée comme une cascade**, et le refus en toutes lettres |
| `Investors` | le registre et les verdicts ; l'IBAN n'est **pas** dans la liste |
| `Subscriptions` | accepter ou refuser une demande, motif obligatoire |
| `Funds` | les véhicules, leurs conditions, leur compte, et **l'actif net du véhicule choisi** |
| `LateCalls` | et, sur chaque ligne, **l'avis à envoyer** : lu avant d'être envoyé, dans la langue de l'investisseur |
| `Portfolio` `Calls` `MyDistributions` `Statement` | l'espace de l'investisseur |
| `profile/SecuritySection` + `security/TwoFactorStep` + `security/TwoFactorBanner` | Mon profil › Sécurité (QR code, codes de secours montrés une fois, nouveaux codes, désactivation avec mot de passe et code), l'étape « Code de vérification » de la connexion (aussi après un lien de mot de passe), le bandeau « Protégez votre compte » pour qui gère le fonds |

**Français, anglais, espagnol et portugais du Brésil** (les deux derniers depuis le 29 nov.
2026, décision du propriétaire du 28 nov.), un seul bouton de langue à drapeaux SVG, clé de
stockage partagée avec les produits frères (`lecomptoir-lang`). Une langue se déclare dans
`SUPPORTED_LANGS` (`src/i18n/index.ts`) et par son catalogue `src/i18n/locales/<code>.json` ;
`resolveLang` est la seule porte d'un code (« pt-BR » n'est jamais coupé en « pt », « es-CO »
lit l'espagnol). Les catalogues sont **écrits à la main** et `npm run i18n:check` refuse, pour
chacun, une clé manquante ou en trop, une entrée identique à sa version française et une
variable ou une balise perdue. Montants, jours et pourcentages suivent la langue
(`INTL_TAGS` : `es-CO`, `pt-BR`), jamais leur valeur.

Côté serveur, le français et l'anglais restent côte à côte au site d'appel (`pick(fr, en)`) ;
l'espagnol et le portugais vivent dans `app/core/locales/<code>.json`, un catalogue clé = la
phrase française (le mécanisme d'Immo), lu par `pick` ; une phrase formatée y est un motif
`{0}`, `{1}`. `app/core/i18n_sentences.py` inventorie chaque phrase d'un `pick` et
`tests_unit/test_the_server_speaks_four_languages.py` refuse une phrase sans ses deux
traductions : reformuler le français, c'est rouvrir la traduction. Une phrase inconnue du
catalogue se lit en français. Les textes juridiques (CGU, CGV, accord, confidentialité)
viennent d'Alice dans la langue demandée, en français tant qu'elle n'en a pas d'autre.

🔴 **Et les phrases du serveur se traduisent au serveur.** Ce produit refuse pour des motifs
qui sont sa raison d'être — les prêteurs ne sont pas couverts, ce prêt n'a pas d'échéancier
enregistré, ce virement est une entrée — et l'interface affiche `detail` tel quel. Le client
envoie donc `Accept-Language` depuis le choix fait dans le sélecteur, et non celui du système
d'exploitation. Deux gardes le tiennent : l'une exige que **toute** phrase posée dans un
emplacement lu par un humain passe par `pick(fr, en)` sans regarder la langue, l'autre
cherche du français resté dehors. La première existe parce que la seconde ne peut pas
suffire : « Statut inconnu » ne porte ni accent ni article, et a traversé trois balayages.

## Déploiement

`git push` sur `main` suffit : le pipeline lance **les gardes d'abord** (ruff + 99 tests
serveur, puis `i18n:check` + `tsc` + vitest), construit les deux images, les pousse sur
ghcr.io, et le VPS les tire. Les produits frères déploient sans passer leurs tests ; ici la
valeur du produit **est** l'arithmétique, et une erreur y est invisible.

| Élément | Valeur |
|---|---|
| Domaine | `invest.lecomptoir-services.com`, certificat dédié |
| Projet compose | **`invest`** — jamais `docker` : le préfixe nomme les volumes, et un mauvais projet monte un volume **vide** |
| Conteneurs | `invest_backend` (8001), `invest_frontend` (80) ; la base est sur le serveur des bases (voir plus bas) |
| Réseau | `lecomptoir_net` (partagé), proxy `edge_nginx` |
| Secrets | `~/LeComptoirInvest/backend/.env.prod` sur le VPS, **hors dépôt** |

Les migrations tournent dans le `CMD` de l'image, **avant** uvicorn : un échec arrête le
conteneur, qui boucle à la vue de tous plutôt que de servir un ancien schéma.

### Un déploiement commencé n'est jamais annulé (28 nov 2026)

Décision du propriétaire du 28 nov 2026 (« oui pour les 11 »), même remède qu'Immo
(7b30d3c5, dont le déploiement avait été coupé en plein vol le 27 nov : 502) :

- plus de groupe de concurrence au niveau du workflow : le contrôle et `build-push` ont
  chacun leur groupe, annulable par un push plus récent ; `deploy` a un groupe unique pour
  la production, sans annulation : un déploiement commencé va au bout, le suivant attend ;
- un contrôle annulé par un push plus récent ne rougit pas la porte : le commit dépassé
  n'est ni construit ni déployé (run vert) ; le contrôle tourne à chaque push (pas de
  filtre de chemins), le run plus récent revérifie donc tout ;
- la première étape de `deploy`, « Pas derriere un deploiement plus recent », arrête en
  vert un run dépassé quand un run plus récent a déjà déployé ;
- pour lire un run : un run vert dont `deploy` ou l'étape « Pull & up sur le VPS » est
  sauté n'a RIEN déployé ;
- garde : `test_a_deployment_is_never_cancelled_and_checks_follow_the_last_deployment.py`.
- les actions de GitHub (`actions/checkout`, `setup-node`, `setup-python`, `docker/*`, `dorny/paths-filter`...) tournent en Node 24, chacune à une version précise, jamais `@main` (« oui pour les trois », 28 nov 2026). La garde `backend/tests_unit/test_every_action_is_pinned_and_never_runs_on_node_20.py` (dans les tests du dépôt, sans nouveau job) le vérifie à chaque run : une action non figée (`@main`, `@master`, une branche, une majeure nue comme `@v7` ; seulement `vX.Y.Z` ou un SHA), une majeure encore en Node 20 (premières majeures en Node 24 tenues dans le test, lues sur GitHub le 28 nov 2026) ou une action inconnue de sa liste font rougir les tests (second « oui pour les trois », 28 nov 2026).

## 🔴 L'avis d'appel de fonds, et la seule phrase écrite pour quelqu'un d'autre

Partout ailleurs, celui qui lit **est** celui qui appelle : `Accept-Language` suffit. Un avis
d'appel est différent — un gestionnaire clique, un **investisseur** lit. Le rendre dans la
langue du gestionnaire enverrait une mise en demeure en français à un investisseur
britannique, et rien dans le produit n'aurait l'air anormal : le montant, la référence et la
date seraient justes. C'est ce que `i18n.use_lang()` sert à empêcher, et c'est son seul
appelant.

| Décision | Pourquoi |
|---|---|
| La langue vient de **son compte** (une fois connecté), sinon de la **Langue des courriers** de sa fiche (`investors.locale`), sinon de la **langue de la société** (le réglage « Langue de la société » de Mon profil, `users.letter_locale` sur la ligne de la société, `PUT /account/letter-language`, 29 nov 2026 ; non choisie, la langue de son compte une fois connecté, comme avant), sinon du français ; une seule fonction, `services/recipient_language.of_investor`, lue par l'avis, la relance et le relevé (29 nov 2026) | son propre choix prime sur ce que le fonds a noté ; **jamais** la langue de celui qui clique (`tests_unit/test_a_letter_never_reads_the_language_of_whoever_clicks.py`) ; **rien** n'est déduit du pays (la Belgique est FR et NL, la Suisse FR, DE et IT, le Canada FR et EN) |
| La Langue des courriers se saisit **dans le registre**, à l'ajout et ensuite (`PUT /investors/{id}/language`), parmi les quatre langues du produit ; vide = « non précisée » (NULL), jamais « fr » | jusqu'au 29 nov 2026 aucune route ni aucun écran ne l'écrivait (Pydantic l'ignorait à l'ajout) : tout investisseur sans compte recevait du français ; la modification entre au journal d'audit |
| **Lire n'est pas envoyer** : deux routes | un écran qui marquerait l'appel notifié en affichant le texte ferait taire la liste de relance pour quiconque a seulement regardé |
| Un envoi refusé **n'enregistre rien** | `never_notified` distingue « on ne lui a jamais écrit » de « il est en retard » ; une marque fausse transforme l'omission du fonds en reproche à l'investisseur |
| La relance demande **ce qui manque**, jamais l'appel entier | le paiement partiel est la norme ; réclamer le tout se lit « ils ont perdu mon virement » |
| Le taux annoncé est **celui que l'appel porte** | changer un paramètre du fonds ne doit pas réécrire ce qu'un investisseur a lu sur une mise en demeure déjà partie |
| Le texte est en **clair, pas en HTML** | la référence que l'investisseur recopie est le seul lien entre son virement et l'appel |

Le relevé annuel porte ses intitulés pour la même raison : c'est un document qui **part**, et
qui n'a pas d'interface pour le traduire chez son lecteur.

### Où se configure l'envoi

🔴 **Dans Alice, pas dans un fichier.** La règle de la plateforme : la configuration passe par
la console, l'environnement n'est qu'un repli. `app/services/comm_config.py` demande
`/internal/comm-config?app=invest` (cache 5 min) et pose les valeurs **non vides** d'Alice
par-dessus l'environnement. Alice injoignable, l'envoi continue sur ce que porte
l'environnement : une console indisponible ne doit pas empêcher un fonds d'écrire.

| Ce qui est mutualisé | Ce qui ne l'est jamais |
|---|---|
| La **connexion** : `~/shared/smtp.env` sur le VPS, monté par le compose **avant** le `.env.prod` du produit. Un relais, un identifiant, une rotation en un seul endroit. | L'**identité** : `SMTP_FROM_EMAIL` et `SMTP_FROM_NAME`, saisis par portée dans « Système de communication ». |

Invest était le **quatrième produit et le seul absent du magasin**, parce qu'au moment où il a
été créé il n'envoyait rien.

🔴 **`SMTP_FROM_EMAIL` n'a aucun défaut, nulle part.** Il valait « noreply@lecomptoirimmo.fr »
dans Alice, et le semis l'inscrivait dans la ligne de chaque portée : le nom d'expéditeur
disait « Le Comptoir Invest » pendant que l'enveloppe disait « lecomptoirimmo.fr », et c'est
l'enveloppe que regarde la banque du destinataire. Le nom avait été corrigé, l'adresse une
ligne plus bas dans la même expression ne l'avait pas été. Un nom peut se dériver de la
portée ; **une adresse ne se devine pas**, personne ne sait quel domaine ce fonds possède.
Vide, l'envoi se refuse en le disant.

⚠️ Le relais filtre par IP : un envoi qui échoue depuis un nouvel hôte en « 525 Unauthorized
IP », c'est d'abord ça, et le message ne parle pas d'IP.

## L'espace est effacé au bout des 30 jours d'export (13 nov 2026)

Décision du propriétaire du 13 nov (CGV 7.4, accord de traitement 11). Alice fixe le jour et
liste les espaces à effacer ; Invest planifie au plus tard de son jour et du sien
(`core/self_delete.py`, le noyau commun à tous les produits), envoie l'avis sept jours avant
dans la langue du titulaire, et le jour venu n'efface que sur une réponse fraîche d'Alice
(terminée, pas une démonstration, jour atteint), sans lien avec une autre société, sans
compte de la plateforme rattaché, et s'il reste un compte capable d'administrer ; sinon
l'effacement est retenu et le journal dit pourquoi. La purge (`services/firm_purge.py`)
emporte les fonds, le registre, les souscriptions, la trésorerie, les projets, l'équipe et
les comptes des investisseurs ; Alice est prévenue et garde ses factures. La suppression
depuis la console, elle, ne supprime que le compte, comme avant. Une écriture pendant les 30
jours est refusée sur place (« Abonnement terminé : lecture et export seulement jusqu'au
JJ/MM/AAAA », lien vers Mon abonnement, le formulaire reste ouvert), et les dates des
bandeaux s'écrivent JJ/MM/AAAA. `docs/THE_SPACE_IS_ERASED_AFTER_THE_EXPORT_DAYS.md`.

## Ce qui n'existe pas encore

Le relevé annuel en PDF, et l'envoi programmé (aujourd'hui c'est le gestionnaire qui
déclenche chaque avis depuis l'écran des appels en retard).

`app/startup/bootstrap.py` crée le premier gestionnaire — et **seulement** si personne ne
peut administrer le fonds.

---

## Démarrer

**🔴 Ce produit a SA PROPRE base.** Ni un schéma dans celle d'un autre, ni une base
partagée : le registre des investisseurs et les mouvements bancaires du fonds ne partagent
ni sauvegarde, ni restauration, ni export avec un outil de gestion locative.

```sql
CREATE ROLE invest_user LOGIN PASSWORD '...';
CREATE DATABASE lecomptoirinvest OWNER invest_user;
```

```
cd backend && pip install -r requirements-dev.txt   # runtime + pytest + ruff
cp .env.example .env        # puis renseigner SECRET_KEY et DATABASE_URL
python -m alembic upgrade head
python -m pytest -q

cd ../frontend && npm install && npm run dev
```

L'API écoute sur **8001**, l'interface sur **5175** — et ces numéros ne sont pas libres :
Le Comptoir Immo occupe déjà 8000, 5173, 5174 et 5180. Deux applications qui se disputent
un port, c'est un écran qui sert les données d'un autre produit à quelqu'un qui fait
confiance à la barre d'adresse.

La suite **refuse de démarrer** si la base dédiée est absente, plutôt que de se rabattre
sur une autre. `INVEST_TEST_DB` permet de passer outre, sciemment.

⚠️ `SECRET_KEY` n'a **aucune valeur par défaut**. Un repli donnerait à tout déploiement qui
l'oublie la même clé de chiffrement, c'est-à-dire aucun chiffrement avec l'apparence du
contraire.

## 🔑 Rotation de la clé des données

**Ce qui est chiffré** : l'IBAN de chaque investisseur (`investors.iban_encrypted`, Fernet),
et son **empreinte** (`investors.iban_fingerprint`), un HMAC-SHA256 qui permet de
reconnaître un virement sans rien déchiffrer. Le journal d'audit ne garde de ces colonnes
que `***`.

**La clé** est un **trousseau** : `DATA_ENCRYPTION_KEYS`, des clés Fernet séparées par des
virgules. **La première chiffre, toutes déchiffrent.** Tant que la variable est vide, le
trousseau est exactement l'ancienne clé, **dérivée de `SECRET_KEY`** (SHA-256), et
l'empreinte est l'ancien hachage salé par `SECRET_KEY` : un déploiement ne change rien.

🔴 **Tant que la clé n'est pas explicite, changer `SECRET_KEY` rend tous les IBAN
illisibles.** La première chose à faire est donc l'étape « Expliciter » ci-dessous ; après
elle, `SECRET_KEY` ne signe plus que les sessions et se change sans toucher aux données.

Tout se fait avec **un seul script**, `docs/rotation_cle_donnees.ps1`, lancé depuis
PowerShell sur le poste qui a les accès `ssh lecomptoir-vps` (serveur des applications) et
`ssh lecomptoir-db` (serveur des bases), précédé de la règle d'encodage :
`$OutputEncoding = New-Object System.Text.UTF8Encoding $false; .\docs\rotation_cle_donnees.ps1 -Produit invest -Apercu`. Il n'affiche jamais une clé ni
un IBAN : seulement des comptes et des empreintes courtes de 8 caractères qui désignent une
clé sans la révéler. Il s'arrête à la première erreur.

| Étape | Commande | Ce qu'elle fait |
|---|---|---|
| 0. Regarder | `.\docs\rotation_cle_donnees.ps1 -Produit invest -Apercu` | l'état du trousseau (fichier et conteneur), puis combien de valeurs sont sur la clé courante, à rechiffrer, illisibles. **N'écrit rien.** |
| 1. Expliciter (une fois) | `.\docs\rotation_cle_donnees.ps1 -Produit invest -Expliciter` | sauvegarde de la base (sur le serveur des bases), copie datée de `.env.prod`, écrit la clé **dérivée d'aujourd'hui** comme clé explicite (les valeurs n'en changent pas), recrée `invest_backend`, recalcule les empreintes, preuve. Rejouable : la 2e fois dit « DEJA FAIT ». |
| 2. Tourner | `.\docs\rotation_cle_donnees.ps1 -Produit invest` | sauvegarde, copie de `.env.prod`, **nouvelle clé en tête**, l'ancienne en second, recrée le conteneur, vérifie qu'il lit ce trousseau, aperçu, rechiffrement, **preuve**. |
| 3. Retirer l'ancienne | `.\docs\rotation_cle_donnees.ps1 -Produit invest -RetirerAnciennes` | seulement si **tout** s'ouvre avec la clé courante seule ; ne garde qu'elle, recrée, revérifie, et remet l'ancien trousseau si une seule valeur ne s'ouvrait plus. |
| Reprise | `.\docs\rotation_cle_donnees.ps1 -Produit invest -Rechiffrer` | relance le rechiffrement sans changer de clé (après une coupure, par exemple). |

**La preuve** (`python -m app.services.reencrypt`, dans le conteneur) : chaque IBAN s'ouvre
avec la clé courante **seule**, les comptes avant et après sont égaux, chacun se déchiffre
**à l'identique** (comparé par empreinte en mémoire), chaque empreinte est à jour, et le
journal ne garde aucune copie chiffrée. Le passage laisse une ligne
`encryption.reencrypt` dans le journal d'audit (comptes, durée, clé courante désignée par
son empreinte courte). `--apercu` compte sans écrire ; `--verifier` répond 0 seulement si
tout est déjà sur la clé courante seule. Une valeur qu'aucune clé n'ouvre arrête tout
**avant la première écriture**, en donnant l'identifiant de la ligne.

⚠️ **Les sauvegardes faites avant une rotation ne s'ouvrent qu'avec l'ancienne clé.** Elle
reste dans la copie datée `backend/.env.prod.avant-cle-AAAAMMJJ-HHMMSS` (chmod 600) : la
garder tant que ces sauvegardes existent.

**La sauvegarde de la base, avant toute écriture.** Le script travaille en trois temps et
s'arrête à la première erreur :

1. **serveur des applications** : les vérifications (trousseau du fichier et du conteneur,
   aperçu, base visée par `DATABASE_URL`) ; **rien n'est écrit**, et `-Apercu` s'arrête là ;
2. **serveur des bases** : `pg_dump -Fc` de la base du produit (`lecomptoirinvest`) **dans le conteneur
   `bases_postgres`**, vérifié par `pg_restore -l`, rangé sur ce serveur dans
   `~/backups/rotation-cle/invest_AAAAMMJJ-HHMMSS.dump` (chmod 600) ;
3. **serveur des applications** : les vérifications refaites, puis la copie de `.env.prod`
   (même horodatage que la sauvegarde), le trousseau, la recréation du conteneur, le
   rechiffrement et la preuve.

Depuis le 14 nov 2026 la base ne vit plus dans un conteneur du serveur des applications :
le script ne s'adresse qu'à `bases_postgres`, et une garde
(`backend/tests_unit/test_no_file_names_a_retired_database_container.py`)
refuse tout fichier du dépôt qui nommerait encore un conteneur de base retiré.

## ⚠️ Le cadre réglementaire décide de colonnes, pas seulement de droit

Identification des investisseurs et origine des fonds, version du document d'information
reçue par chacun, bulletin de souscription horodaté, preuve d'envoi des relevés. Ce sont des
champs et des dates. Ajoutés après coup sur un historique déjà constitué, ils ne se
remplissent jamais complètement.

La forme juridique du véhicule se décide avec un conseil ; elle change ce que l'outil doit
enregistrer, et c'est à ce titre qu'elle est un sujet d'ingénierie ici.

## Base de données en production

Décision du propriétaire du 14 nov 2026 : « un besoin, un code », la même chose dans les douze produits.

- La base vit sur le **serveur des bases** depuis le 14 nov 2026 : un seul PostgreSQL 16 (`bases_postgres`) pour les douze produits, joint par un tunnel WireGuard à l'**adresse de service `10.66.0.10`**. Aucun compose de déploiement ne démarre de base.
- **Une adresse complète** : `DATABASE_URL` (`postgresql+asyncpg://<rôle>:<mot de passe>@10.66.0.10:5432/<base>`), dans `backend/.env.prod` sur le VPS, hors dépôt. Basculer un jour sur un serveur de secours ne demandera que de déplacer l'adresse de service.
- **`/health` sonde vraiment la base** : une connexion à part, hors réserve, `SELECT 1`, 5 s au plus, verdict réutilisé 5 s ; `503` et `database_unavailable` si elle ne répond pas. Le déploiement, Docker et la supervision de Portail360 le voient.
- **Même réserve de connexions partout** : `DB_POOL_SIZE` (5 par défaut) et `DB_MAX_OVERFLOW` (10), par processus, soit 315 connexions au pire pour les douze produits sur les 600 du serveur ; `pool_pre_ping` vérifie chaque connexion avant usage, pour qu'une coupure du tunnel ne laisse pas de connexions mortes.
