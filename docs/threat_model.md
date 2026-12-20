# Modèle de menace — fraude documentaire et faux ordres de virement dans la logistique portuaire

Ce document décrit les menaces que CargoTrust cherche à réduire. Il est volontairement **défensif** : il décrit des scénarios connus pour concevoir les contrôles, sans mode opératoire détaillé.

## 1. Contexte

Le corridor Djibouti–Éthiopie fait circuler chaque jour un grand volume de documents entre de nombreux acteurs : transitaires, agents maritimes, armateurs, terminaux, importateurs, transporteurs routiers, banques. Ces documents sont des factures de fret et de manutention, des connaissements (B/L), des déclarations VGM, des bons à délivrer (e-DO) et des avis de paiement. Ils circulent surtout **par e-mail, en PDF**, souvent sous pression (surestaries, immobilisation des conteneurs, clôtures de navire). Ces conditions favorisent deux familles de fraude :

1. **La compromission de messagerie professionnelle (BEC)** et la **fraude au président** : l'attaquant obtient un paiement sur son propre compte en se faisant passer pour un fournisseur ou un dirigeant.
2. **La falsification documentaire** : modification d'un montant, d'un bénéficiaire, d'un numéro de conteneur ou d'une mention de remise, pour détourner un paiement ou une marchandise.

## 2. Actifs à protéger

| Actif | Conséquence d'une atteinte |
|---|---|
| Fonds des importateurs et transitaires | Virement irréversible vers un compte frauduleux |
| Marchandise (conteneurs) | Remise à une mauvaise partie à l'aide d'un e-DO ou d'un B/L falsifié |
| Données de sécurité (VGM) | Déclaration de masse erronée : risque pour la sécurité du navire (SOLAS) |
| Réputation de la place portuaire | Perte de confiance des chargeurs et des banques correspondantes |

## 3. Attaquants

| Profil | Moyens | Objectif |
|---|---|---|
| Fraudeur opportuniste | Éditeur PDF en ligne, faux domaine bon marché | Gonfler une facture, changer un IBAN |
| Groupe BEC organisé | Boîte mail compromise ou domaine sosie, ingénierie sociale, connaissance des échanges en cours | Détourner un paiement important au bon moment |
| Initié | Accès aux modèles de documents et au système d'émission | Recréer un document « propre » |

## 4. Scénarios et couverture

| # | Scénario | Exemple dans le port | Contrôles CargoTrust | Couverture |
|---|---|---|---|---|
| S1 | **Changement d'IBAN** sur une vraie facture (retouche du PDF) | Facture de manutention dont le RIB est remplacé | Registre (compte absent de l'historique), forensique (cache, outil d'édition, dates), indices de langage dans l'e-mail | Bonne si le fournisseur est dans le registre |
| S2 | **Domaine sosie** + facture authentique réutilisée | `sabeen-rnaritime.example` au lieu de `sabeen-maritime.example` | Similarité de domaine, DMARC, Reply-To, IBAN de l'e-mail différent de celui du PDF | Bonne |
| S3 | **Boîte mail réellement compromise** (SPF/DKIM/DMARC valides) | Message envoyé depuis le vrai compte du fournisseur | Registre (nouveau compte), indices de langage (urgence, nouveau compte, « pas joignable ») | Partielle : l'authentification e-mail ne voit rien |
| S4 | **Montant modifié** par un cache blanc | Total de facture gonflé | Texte masqué (ordre de dessin), incohérence arithmétique, police | Bonne |
| S5 | **Révision incrémentale** (texte ajouté après coup) | Mention « Remise autorisée à … » ajoutée sur un e-DO | Révisions avec comparaison du contenu d'origine, métadonnées | Bonne si le PDF n'a pas été « aplati » |
| S6 | **Numéro de conteneur inventé** | B/L ou VGM avec un conteneur inexistant | ISO 6346 | Bonne pour une clé fausse ; nulle si le numéro est valide mais appartient à un autre conteneur |
| S7 | **Document recréé de zéro** avec le bon gabarit | Facture refaite avec un nouvel IBAN ou des quantités gonflées | Registre (IBAN), arithmétique ; **la forensique ne voit rien** | Partielle : nulle si tout est cohérent |
| S8 | **Fraude au président** (urgence, confidentialité) | « Le DG demande ce virement discret aujourd'hui » | Indices de langage (autorité, confidentialité, contournement) | Partielle : signal faible, contournable |
| S9 | **Document scanné** pour casser l'analyse | Facture imprimée puis scannée | Signalement de la limite (page image) | Faible : pas d'OCR dans ce prototype |

## 5. Hypothèses de sécurité

- Le **registre fournisseurs** est alimenté par un canal de confiance : comptes vérifiés par un rappel téléphonique sur un numéro connu. S'il est empoisonné, le contrôle S1 devient inopérant.
- L'en-tête `Authentication-Results` est ajouté par **le serveur de réception de l'organisation**. Un en-tête rédigé par l'expéditeur ne doit pas être cru : en production, il faut lire celui de son propre MTA, le serveur de messagerie.
- Les recommandations supposent que l'organisation applique une **procédure de rappel** sur un numéro connu, jamais sur celui fourni dans le document ou l'e-mail suspect.

## 6. Menaces contre CargoTrust lui-même

| Menace | Atténuation |
|---|---|
| Un attaquant teste ses faux contre l'outil jusqu'à obtenir « faible » | Le niveau faible n'est jamais une validation. Le registre et la procédure de rappel restent obligatoires pour tout changement de coordonnées. |
| Empoisonnement du registre (faux « nouveau compte » enregistré) | Ajout d'un compte seulement après rappel, journalisé, avec double validation (à développer). |
| PDF malveillant (exploit dans le parseur) | Analyse dans un processus isolé, bibliothèques à jour, limite de taille (à durcir en production). |
| Fuite de données du registre | Comptes stockés en empreinte et masqués ; chiffrement du fichier à prévoir. |
| Dépendance excessive à l'outil (« l'outil a dit OK ») | Message systématique : « aucun signal détecté » n'est pas une preuve d'authenticité. |

## 7. Hors périmètre

- Détection de malwares dans les pièces jointes (rôle de l'antivirus et de la passerelle mail).
- Vérification de l'existence réelle d'un conteneur, d'un navire ou d'un B/L auprès des transporteurs : intégration possible via les portails des armateurs, prévue au plan d'évolution.
- Signature électronique qualifiée : CargoTrust signale la présence de signatures mais ne les valide pas cryptographiquement.
