# Script de la vidéo de démonstration — 5 minutes maximum

**Format** : capture d'écran avec voix off en français. Deux fenêtres : un terminal et un navigateur ouvert sur `http://localhost:8501`.
**Préparation** (hors caméra) : `pip install -r requirements.txt && pip install -e .`, puis `streamlit run app/streamlit_app.py` dans un second terminal. Police du terminal agrandie (18 pt).

| Temps | Écran | Voix off (texte à lire) |
|---|---|---|
| **0:00 – 0:30** | Titre « CargoTrust » + phrase d'accroche. Puis le schéma de `docs/architecture.md`. | « À Djibouti, des millions de dollars de fret circulent chaque jour par e-mail, en PDF. Un IBAN changé sur une facture, un domaine qui ressemble à celui du fournisseur, et le virement part chez un fraudeur, sans retour possible. CargoTrust est un pré-contrôle qui analyse le document et l'e-mail avant le paiement, et explique en français ce qui cloche. » |
| **0:30 – 1:05** | Terminal : `cargotrust demo` (sortie complète visible). | « Tout fonctionne hors ligne. Voici cinq cas tirés de notre jeu de données synthétique, avec des sociétés fictives. La facture authentique : aucun signal. Attention, l'outil ne dit jamais "authentique", seulement "aucun signal détecté". Le faux ordre de virement : risque élevé. Le montant masqué : risque élevé. Le conteneur invalide : risque moyen. Et le dernier cas, un document entièrement recréé : rien n'est détecté. On y reviendra, c'est notre limite assumée. » |
| **1:05 – 2:15** | Navigateur, onglet **Analyser** : choisir l'exemple `F6_lookalike_email_01`, cliquer **Charger un exemple**. Montrer la jauge (99), puis dérouler les constats. | « Cas réel type : une facture de Sabeen Maritime arrive, avec un e-mail qui demande de payer sur un nouveau compte. CargoTrust compare le domaine de l'expéditeur au registre : "sabeen-rnaritime", avec "r-n" à la place du "m". Le DMARC est en échec, les réponses partent vers une autre adresse, le texte cumule urgence et confidentialité, et l'IBAN de l'e-mail n'est pas dans l'historique du fournisseur. Chaque constat a sa preuve. La recommandation est concrète : ne payez pas, rappelez le fournisseur sur le numéro déjà connu, pas celui de l'e-mail. » |
| **2:15 – 3:00** | Charger l'exemple `F3_white_rect_amount_01`. Ouvrir le constat « texte masqué » et sa preuve. Puis télécharger et ouvrir le PDF pour montrer qu'à l'œil nu, rien ne se voit. | « Deuxième fraude : le total a été recouvert d'un rectangle blanc, puis réécrit. À l'écran, le document paraît parfait. CargoTrust lit l'ordre de dessin du PDF : il retrouve l'ancien montant caché dessous, et l'arithmétique ne tombe plus juste. Sous-total plus TVA ne donne pas le total affiché. » |
| **3:00 – 3:30** | Charger `F4_invalid_container_01_bl` : constat ISO 6346 avec clé attendue et clé trouvée. | « Contrôles métier déterministes, sans IA, donc sans hallucination : la clé ISO 6346 du conteneur, le numéro IMO du navire, l'IBAN modulo 97, la cohérence du VGM. Ici, la clé attendue est 5 et le document indique 4 : ce conteneur n'existe pas. » |
| **3:30 – 4:20** | Onglet **Évaluation** : métriques, tableau par type, courbe du seuil, tableau des échecs. | « Nous avons évalué le prototype sur 70 documents synthétiques, dont 35 falsifiés selon 7 techniques. 91 % sont signalés, sans faux positif sur ce jeu. Mais soyons honnêtes : ce sont nos propres données, ces chiffres ne valent pas des conditions réelles. Et nous montrons nos échecs : un document recréé proprement, avec une arithmétique cohérente, échappe à tout contrôle forensique. Seul l'historique métier peut le voir. C'est pour cela que CargoTrust complète la procédure de rappel du fournisseur, sans la remplacer. » |
| **4:20 – 4:50** | Onglet **Registre fournisseurs**, puis `docs/limits.md` à l'écran. | « Le registre des fournisseurs est le cœur anti-BEC. Les comptes y sont stockés en empreinte et masqués. Les prochaines étapes : un pilote avec des transitaires et une banque de la place sur des documents réels anonymisés, l'OCR pour les scans, et le recoupement avec les portails des armateurs. » |
| **4:50 – 5:00** | Écran final : « CargoTrust — pré-contrôle, pas certificat » + lien vers le dépôt. | « CargoTrust : vérifier avant de payer. Merci. » |

**Durée totale : 5:00.** Si la vidéo dépasse, raccourcir en priorité le segment 3:00 – 3:30.

## Commandes de secours (si l'interface ne démarre pas)

```bash
cargotrust analyze data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.pdf \
  --eml data/synthetic/dataset/forged/SYNTHETIQUE_F6_lookalike_email_01_invoice.eml
cargotrust analyze data/synthetic/dataset/forged/SYNTHETIQUE_F3_white_rect_amount_01_invoice.pdf
cargotrust eval
```

## Mentions obligatoires à l'écran

- Bandeau permanent ou carton de début : « Données SYNTHÉTIQUES — sociétés, domaines et comptes fictifs ».
- Aucun vrai nom d'entreprise, de personne, de numéro de téléphone ni d'IBAN ne doit apparaître (ni dans le navigateur, ni dans le terminal, ni dans les notifications).
