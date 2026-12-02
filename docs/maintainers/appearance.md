# Swift Click — charte d’interface

Références : [Apple Color](https://developer.apple.com/design/human-interface-guidelines/color), [Dark Mode](https://developer.apple.com/design/human-interface-guidelines/dark-mode), [Typography](https://developer.apple.com/design/human-interface-guidelines/typography).

## Principes

Une hiérarchie par surfaces chaudes et typographie, avec une seule couleur, le terracotta, réservée aux actions et à la sélection. Chaque bouton porte un symbole dessiné avec Qt. Les choix se font en un clic, avec des puces visibles : aucun menu déroulant. Les textes tiennent en une ligne.

## Règles

- Police Segoe UI ; corps de 14 px, titre de page de 26 px en gras.
- Clair : fond ivoire `#faf9f5`, surfaces blanches. Sombre : fond anthracite chaud `#1c1b19`, surfaces `#262523`.
- Accent terracotta (`#b4532f` clair, `#e08b6b` sombre), vert pour les connexions actives, rouge pour les suppressions et les problèmes.
- Cartes arrondies à 16 px ; boutons, champs et puces à 10 px.
- Navigation principale en contrôle segmenté ; sous-navigation en onglets soulignés.
- Icônes au trait de 1,7 px, encre adaptée au thème ; blanches ou anthracite sur les boutons principaux.
- Logo `assets/swift-click.svg`, décliné en `app.ico` et `app-mark.png`.
- Couleurs et styles regroupés dans `swift_click/ui/theme.py` ; sélecteur à puces `ChoiceGroup` dans `swift_click/ui/controls.py`.

## Apparence

Paramètres → Général → Apparence : Clair, Sombre ou Système. Le changement est immédiat, conserve les saisies en cours et est enregistré dans `interface.ini` sous `ui/appearance`. La valeur initiale est Clair. Le choix est restauré au démarrage. Système suit l’apparence Windows et ses changements pendant la session.

## Vérification

`tools/render_release.py --theme light|dark --output <dossier>` parcourt les dix pages et les éditeurs en français et anglais, à 760 × 620 et 940 × 740. Les tests couvrent le changement d’apparence, la persistance, les dialogues, les icônes existantes et le contraste des principaux couples de couleurs.
