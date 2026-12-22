---
name: verify
description: Vérifie le rendu réel des cartes Coconut (page FR et EN, carte agrandie, impression et PDF A4) par des captures headless du site construit. À utiliser dès qu'une carte, un texte, le générateur, la page ou un style change, ou quand l'utilisateur demande de voir le résultat.
---

# Vérifier un changement

La CI construit le site mais ne regarde pas le résultat : un texte mal placé ou une planche décalée passe avec une CI verte.

## 1. Contrôler et construire

Exécuter les commandes de la section « Commandes de contrôle » d'`AGENTS.md`. Le build écrit `dist/`, que les captures lisent :
le relancer après chaque modification.

## 2. Capturer

Depuis la racine, avec le dossier temporaire de la session pour `<dossier>` et l'identifiant d'une carte modifiée :

```bash
python3 scripts/capture_ui.py --card coconut-030 --out <dossier>
```

Il faut Chrome ou Chromium, et `pdftoppm` (paquet `poppler-utils`). Pour chaque langue, la commande produit :

- `page-*` : la page entière, en bureau (1280 px) et en mobile (390 px) ;
- `carte-*` : la carte agrandie, en bureau et en mobile ;
- `impression-*` : ce que donne le bouton d'impression ;
- `pdf-*` : les planches du PDF à télécharger.

Un message de la console ou un fichier introuvable fait échouer la commande.

## 3. Relire

Ouvrir les images. Pour chaque carte modifiée, relancer avec son identifiant ou ouvrir `dist/images/<id>.jpg` et
`dist/images/en/<id>.jpg`. Vérifier que :

- le changement est visible, dans la bonne langue ;
- aucun texte n'est coupé ou superposé, les pictogrammes et les mots en gras sont dessinés ;
- les planches ont trois colonnes, neuf cartes au plus, et la même disposition à l'impression et dans le PDF.

En mobile, une planche dépasse de l'écran et défile horizontalement : c'est voulu.

Les captures ne couvrent pas la fermeture de la carte agrandie ni une impression sur papier. Elles ne remplacent pas la relecture
humaine des textes et des sources, décrite dans `docs/MAINTENANCE.md`. Dire dans la PR ce qui n'a pas été vu.
