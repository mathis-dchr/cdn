#!/bin/sh
# Démonstration du warm cache : préparation complète ou remise à zéro.
# Utilisation : ./demo.sh [start|reset]
set -e
cd "$(dirname "$0")"

SURROGATES="s1-ca s2-ca s3-ca s1-jp s2-jp s3-jp"
# Du moins important au plus important : le dernier chargé sera le dernier évincé (LRU).
WARM_FILES="jeu_commun2.bin jeu_commun1.bin jeu_connu.bin"
GENERATED_FILES="jeu_connu.bin:8 jeu_commun1.bin:5 jeu_commun2.bin:6 jeu_rare.bin:2 jeu_ancien.bin:3 jeu_lourd.bin:30"

generate() {
    name="${1%%:*}"
    size="${1#*:}"
    [ -f "demo/$name" ] || head -c "$((size * 1024 * 1024))" /dev/urandom > "demo/$name"
}

clear_caches() {
    for s in $SURROGATES; do
        docker exec "clab-cdn-$s" sh -c 'rm -f /files/data/*'
    done
}

start_demo() {
    for f in $GENERATED_FILES; do
        generate "$f"
    done

    docker cp demo/. clab-cdn-origin:/files/
    clear_caches

    for s in $SURROGATES; do
        for f in $WARM_FILES; do
            docker exec "clab-cdn-$s" curl -s -o /dev/null -w "$s $f %{http_code}\n" "http://localhost/$f"
        done
    done
}

reset_project() {
    for f in $GENERATED_FILES; do
        rm -f "demo/${f%%:*}"
    done
    # .gitkeep garde le dossier de l'origin dans git, requis par containerlab au déploiement.
    docker exec clab-cdn-origin find /files -maxdepth 1 -type f ! -name .gitkeep -delete
    clear_caches
}

choice="$1"
if [ -z "$choice" ]; then
    echo "1) Démarrer une démonstration"
    echo "2) Remettre le projet à zéro"
    printf "Choix : "
    read -r choice
fi

case "$choice" in
    1|start) start_demo ;;
    2|reset) reset_project ;;
    *) echo "Choix invalide : $choice" >&2; exit 1 ;;
esac
