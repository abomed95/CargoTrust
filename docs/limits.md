# Limites et risques de CargoTrust

Cette page dit franchement ce que le prototype **ne sait pas faire**. Un outil de sécurité qui cache ses limites crée une fausse confiance, ce qui est plus dangereux que de ne pas avoir d'outil.

## 1. Données synthétiques

- Tous les documents, e-mails, fournisseurs et comptes du dépôt sont **fictifs** et ont été générés par nos scripts (graine fixe).
- Le générateur et le détecteur ont été écrits par la **même équipe** : ils partagent les mêmes gabarits et les mêmes hypothèses. Les taux mesurés (91 % de détection, 0 faux positif) sont donc **optimistes par construction** et **ne doivent pas être cités comme des performances réelles**.
- Une règle (révision incrémentale limitée à des annotations → gravité faible) a été ajustée **après** la première évaluation (voir `DECISIONS.md` n° 13) : il existe un risque de sur-ajustement au jeu synthétique.
- **Prochaine étape indispensable** : une évaluation sur un corpus réel anonymisé, fourni par des partenaires (transitaires, agents maritimes, banques), avec un protocole de confidentialité.

## 2. Document recréé proprement

Un fraudeur qui recrée le document **de zéro**, avec le bon gabarit et une arithmétique cohérente, ne laisse **aucune trace forensique** : pas de cache, pas de révision, des métadonnées normales. Dans le jeu synthétique, deux documents de ce type (quantités gonflées, IBAN inchangé) sont **non détectés**, et c'est voulu. Seuls des contrôles **métier** peuvent attraper ce cas :

- comparaison avec l'historique (compte bancaire, montants habituels, fréquence) ;
- recoupement avec des sources externes (portail de l'armateur pour le B/L, bon de commande, guichet unique) — non implémenté.

## 3. Dépendance au registre fournisseurs

- Le contrôle le plus puissant contre le BEC, le **changement de coordonnées bancaires**, n'existe que si le fournisseur figure dans le registre avec un compte vérifié.
- Un **nouveau fournisseur** donne seulement un signal faible (« absent du registre ») : c'est précisément le moment où le premier paiement doit être vérifié manuellement.
- Un registre **mal tenu ou empoisonné** (compte frauduleux enregistré par erreur) neutralise le contrôle.
- Un changement **légitime** de banque déclenche une alerte : c'est voulu, mais le fournisseur doit être rappelé avant la mise à jour du registre.

## 4. Extraction et gabarits

- L'extraction des champs repose sur des **étiquettes FR/EN** (« Total TTC », « Total due », « IBAN »…). Un gabarit inconnu peut faire échouer l'extraction du total ou des lignes : les contrôles arithmétiques deviennent alors partiels. Le rapport le signale dans « Limites de cette analyse ».
- Pas d'**OCR** (tesseract n'est pas embarqué) : une page scannée est signalée mais pas analysée.
- Les documents en **arabe ou en amharique** ne sont pas gérés.

## 5. Forensique PDF : faux positifs possibles

- De nombreux outils légitimes laissent des traces semblables à celles d'une fraude : signature électronique (révision incrémentale), tampon « bon à payer », compression ou conversion par un service en ligne (Producer « iLovePDF »), impression vers PDF.
- Les caches blancs existent aussi dans des modèles légitimes. Le prototype ne signale que le texte **effectivement masqué**, ou un petit cache **ajouté en fin de flux** avec du texte réécrit dessus.
- Un seul signal forensique ne dépasse donc jamais le niveau « moyen ». La décision revient à un humain.

## 6. E-mail

- L'analyse SPF/DKIM/DMARC lit l'en-tête `Authentication-Results` présent dans le `.eml`. En production, il faut ne faire confiance qu'à l'en-tête ajouté par **son propre** serveur de réception.
- Une **boîte mail réellement compromise** produit des e-mails parfaitement authentifiés : seuls le registre et les indices de langage peuvent alors aider.
- Les indices de langage reposent sur des expressions régulières : un fraudeur prudent les évite, et un e-mail légitime pressant (« urgent », « today ») peut déclencher un signal faible.

## 7. Vie privée et conformité

- Le registre contient des données sur des tiers (fournisseurs, coordonnées bancaires). Le prototype stocke les comptes sous forme d'**empreinte** et d'affichage **masqué**. En production, il faudra : chiffrer le fichier, contrôler les accès, journaliser, fixer une durée de conservation, et respecter le cadre djiboutien de protection des données personnelles.
- Les rapports contiennent des extraits de documents (noms, montants) : ils doivent être traités comme des documents confidentiels.
- La **couche LLM optionnelle** envoie le résumé du rapport (IBAN masqués, mais noms de fournisseurs et montants) à un service externe. Elle est désactivée par défaut et doit le rester si la politique de l'organisation l'interdit.

## 8. Limites techniques et juridiques

- **PyMuPDF** est sous licence AGPL : un déploiement commercial en service réseau impose de publier le code ou d'acquérir une licence commerciale. Une alternative (pypdf + pdfminer) est possible, au prix de la perte de l'ordre de dessin.
- Seuils et poids **choisis à la main**, non calibrés sur des données réelles.
- Le parseur PDF traite des fichiers potentiellement malveillants : en production, il faut l'exécuter dans un processus isolé et limiter la taille des fichiers.
- Pas d'interface de gestion du registre (ajout ou validation de comptes) dans le prototype : uniquement une API Python.

## 9. Ce que CargoTrust n'est pas

- **Pas** un certificat d'authenticité : « aucun signal détecté » ne prouve rien.
- **Pas** un remplaçant du guichet unique portuaire, des contrôles douaniers ou bancaires, ni de la procédure de rappel du fournisseur.
- **Pas** un outil offensif : aucune analyse réseau, aucun contenu d'attaque ; les falsifications générées servent uniquement à tester les contrôles.
