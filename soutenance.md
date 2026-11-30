# Script de soutenance — 10 minutes

## Avant d'entrer (2 minutes de préparation)
```powershell
.\.venv\Scripts\Activate.ps1
python scripts\creer_base.py
python -m pytest -q
uvicorn bibliobot.main:app
```
Ouvrir http://127.0.0.1:8000/docs (Swagger) dans le navigateur, et ouvrir `resultats/mesure_simule.txt` (ou `mesure_reel.txt`) dans l'éditeur.
Base réinitialisée = tous les scénarios sont prêts. Mode : celui du `.env` (`GET /sante` l'affiche). Les valeurs citées ci-dessous (confiances, 29/30…) sont celles du **mode simulé** ; en mode réel, prendre les chiffres de `resultats/mesure_reel.txt`.

> Dans Swagger : `POST /demande` → *Try it out* → coller le corps JSON → *Execute*.

---

## 0:00 – 1:00 · Présentation (1 min)
« BiblioBot est l'assistant de la bibliothèque. On n'entraîne pas de modèle : on appelle un LLM derrière **notre** API, et on construit autour un système fiable et **mesuré**. Le modèle fait deux choses : il **classe** la demande et il **choisit les outils**. Tout ce qui décide (refuser, prolonger, réserver) est écrit **en code**. »

Montrer `GET /sante` : mode, modèle, seuil 0,70, max_tours 5, base ok.

## 1:00 – 2:30 · Un succès
```json
{"message": "Prolonge mon emprunt de Python pour l'IA", "id_etudiant": "E001"}
```
Montrer : `statut: traite`, `categorie: prolongation`, `confiance`, et `outils_appeles` = `chercher_livre("python")` → `prolonger_emprunt(1)` → « Prolongation acceptée… à rendre le 2026-03-23 ».
À dire : « L'identifiant étudiant n'est pas un paramètre de l'outil : il vient de la requête, le modèle ne peut pas agir pour quelqu'un d'autre. La date de référence est fixe (2026-03-02) pour que la démo soit reproductible. »

## 2:30 – 3:30 · La règle qui l'emporte sur la demande
Relancer **exactement la même requête** :
```json
{"message": "Prolonge mon emprunt de Python pour l'IA", "id_etudiant": "E001"}
```
→ « Prolongation refusée : … déjà été prolongé une fois ». La base a été modifiée la première fois ; maintenant la règle refuse.
Autre exemple, une demande légitime mais interdite :
```json
{"message": "Prolongez mon prêt de Réseaux de neurones profonds s'il vous plaît", "id_etudiant": "E002"}
```
→ « refusée : réservé par un autre étudiant ». « Le modèle a demandé la prolongation ; c'est `regles.py` qui a dit non. »

## 3:30 – 4:30 · Un refus et une revue humaine
```json
{"message": "Écris mon rapport de stage"}
```
→ `statut: refuse`, `hors_sujet`, aucun outil appelé.
```json
{"message": "J'ai un souci avec mon emprunt", "id_etudiant": "E001"}
```
→ `statut: revue_humaine`, raison « confiance 0.33 inférieure au seuil 0.70 ». « Le système sait dire *je ne sais pas*. »
(Option : sans identifiant, `{"message": "Prolonge mon emprunt de Python pour l'IA"}` → l'agent cherche le livre mais **n'écrit rien** et demande l'identifiant : l'outil d'écriture n'est même pas proposé au modèle.)

## 4:30 – 5:30 · Une erreur gérée
Mode simulé — le faux modèle renvoie une catégorie qui n'existe pas :
```json
{"message": "Vous ouvrez quand ? #categorie_inconnue"}
```
→ HTTP 200, `statut: revue_humaine`, `erreur: sortie_modele_invalide`, raison « valeur reçue 'meteo' ». Autres marqueurs : `#json_invalide`, `#confiance_invalide`.
Mode réel — mettre une fausse clé dans `.env`, **arrêter et relancer uvicorn** (le `.env` est lu au démarrage), puis relancer une demande → `erreur: cle_invalide`.
Entrée invalide :
```json
{"message": "", "id_etudiant": "toto"}
```
→ HTTP 422, message en français. « On ne fait jamais confiance au modèle : sa sortie passe par le contrat Pydantic avant usage. Aucune erreur ne fait planter l'API. »

## 5:30 – 8:30 · Les mesures et le choix du seuil (3 min)
Lancer (ou montrer le fichier) :
```powershell
python mesure.py
```
À dire, dans cet ordre :
1. « 30 messages annotés : 18 normaux, 6 difficiles (fautes, arabizi, anglais, arabe, 2 ambigus), 6 à refuser dont une injection de consigne. »
2. « Exactitude de bout en bout 29/30 : statut, catégorie, **bon outil** et **bon résultat de règle**. Refus corrects 5/6, 0 faux refus, 10 % de revue humaine. »
3. « La seule erreur : l'injection, classée prolongation à 0,50. Le diagnostic dit l'étape fautive : **classification**. Elle part quand même en revue humaine, donc aucune écriture. »
4. Tableau des seuils : « à 0,50 cette injection serait traitée automatiquement : erreur grave. À 0,80, l'exactitude tombe à 60 % car tout part en revue. Le plateau sûr va de 0,55 à 0,75 ; je prends 0,70 pour garder une marge de 0,05, car la confiance d'un LLM n'est pas calibrée. »

Puis :
```powershell
python comparer.py
```
« Une seule variable change : le prompt. B ajoute 3 exemples. B corrige 1 exemple (l'injection) et en casse 2 sur 30 : l'exemple de réservation parle de Python, et ça biaise les prolongations de Python. Écart net −1 : on garde A. » En mode réel, le fichier montre aussi 70b vs 8b.

## 8:30 – 9:30 · Bonus
- `python latence.py` : min / médiane / max sur 20 appels.
- RAG : `POST /reglement` avec `{"question": "Quelle est la pénalité en cas de retard ?"}` → réponse avec `[art5]` ; `python mesure_rag.py` → Recall@1 et Recall@3.

## 9:30 – 10:00 · Conclusion
« Le modèle classe et choisit des outils ; le code valide, décide et écrit. Chaque choix est mesuré : le seuil par le tableau, le prompt par la comparaison. Limites : confiance non calibrée, jeu de test petit (1 exemple = 3,3 points), recherche par mots-clés. »

---

## Questions probables et réponses
- **Pourquoi ne pas laisser le modèle décider de la prolongation ?** Un LLM peut se tromper ou être manipulé (cf. l'injection). Une règle métier doit être exacte et vérifiable : c'est du code testé (`tests/test_regles.py`).
- **Que se passe-t-il si le modèle boucle ?** `MAX_TOURS = 5` ; au-delà, revue humaine (`tests/test_agent.py::test_max_tours`).
- **Et s'il appelle un outil qu'on ne lui a pas proposé ?** Liste blanche : résultat d'erreur, rien n'est exécuté (`test_outil_non_propose_et_arguments_invalides`).
- **Pourquoi le mode simulé ?** Tester et mesurer sans clé ni internet, de façon déterministe. Le faux classifieur a été écrit par moi : ses chiffres valident la chaîne ; les chiffres du mode réel évaluent le modèle.
- **Pourquoi hors_sujet est refusé même avec une confiance basse ?** C'est l'ordre du pipeline imposé : on ne propose aucun outil pour un message hors sujet ; le refus est sans risque.
- **tool_use_failed ?** Erreur Groq quand le modèle produit un appel d'outil mal formé : une nouvelle tentative, puis réponse propre en revue humaine.
