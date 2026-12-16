# Swift Click — notes d’architecture

L’interface PySide6, le Bluetooth et MyWhoosh partagent la boucle asyncio de qasync. settings.py valide le schéma 6, migre les schémas précédents et vérifie les positions nommées. controller.py gère les gestes exclusifs et le maintien. media_controls.py envoie les touches multimédia de Windows ou de macOS. mouse_controls.py utilise les pixels physiques du bureau ; un crochet souris posé le temps d’un clic seulement détecte les mouvements physiques de la souris.

Les envois au système sont effectués sur un thread pour garder la boucle réactive. Chaque appui possède un signal d’annulation. Une perte Bluetooth ou la fermeture annule les tâches de répétition et les actions en attente. La fermeture attend au plus 30 secondes la manette et le réseau, puis quitte dans tous les cas.

server.py écoute sur le port 8080, ou sur un port libre si un autre programme l’occupe ; le port réellement utilisé est annoncé en mDNS. Un jeu qui se reconnecte depuis le même appareil remplace son ancienne connexion ; un autre appareil ne peut pas déconnecter le jeu. Le panneau d’état local (127.0.0.1:8765) ne démarre qu’avec l’option --panel. L’interface se rafraîchit dès qu’un état change, sinon une fois par seconde.

La séquence de maintien éveillé est restreinte à la Click V2 droite 1.2.0 et à l’accord enregistré. Elle peut effacer l’emplacement secondaire du firmware. Aucun bloc d’image ni commande d’activation de firmware n’est transféré. La manette termine la session environ 15 s après son ouverture (réponse 08 05) mais reste éveillée tant que son statut est lu toutes les 15 s ; une nouvelle session est ouverte toutes les trois minutes (OAD_RENEW_S), et à chaque liaison. Chaque ouverture peut effacer l’emplacement secondaire. Le 16/12/2026, une session unique par connexion (version du 29/11) a été comparée sur la manette : sans renouvellement, la reprise préventive coupait la liaison environ 6 s toutes les 52 s. Si une ouverture échoue, la reprise préventive selon idle_recovery_s prend le relais. La fermeture tente de confirmer l’annulation, y compris après une reconnexion bornée si la liaison a été interrompue.

La séquence a été mesurée pendant dix minutes sur une manette physique. L’endurance d’une séance complète et l’usure à long terme restent à qualifier. Un fonctionnement sans maintien utilise la reprise préventive du contrôleur selon idle_recovery_s.

Les anciennes versions sont conservées dans Git. Voir design-notes.md pour les gestes et la migration, RELEASING.md pour la livraison et MACOS.md pour les vérifications sur Mac.
