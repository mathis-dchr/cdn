#!/bin/bash
# Utilisation :
#   ./test.sh request <contenu> [utilisateur]   code HTTP et en-tête X-Cache (u1-ca par défaut)
#   ./test.sh cache [site]                      contenus en cache sur chaque surrogate (ca par défaut)
set -e

user_port() {
    case "$1" in
        u1-ca) echo 1001 ;;
        u2-ca) echo 1002 ;;
        u1-jp) echo 1003 ;;
        u2-jp) echo 1004 ;;
        *) echo "Utilisateur inconnu : $1" >&2; exit 1 ;;
    esac
}

request() {
    port=$(user_port "${2:-u1-ca}")
    curl -s -o /dev/null -D - -x "http://127.0.0.1:$port" "http://10.0.0.1/$1" | grep -iE '^(HTTP|X-Cache)'
}

show_cache() {
    site="${1:-ca}"
    for s in "s1-$site" "s2-$site" "s3-$site"; do
        echo "$s : $(docker exec "clab-cdn-$s" ls /files/data | tr '\n' ' ')"
    done
}

case "$1" in
    request)
        [ -n "$2" ] || { echo "Veuillez préciser un contenu" >&2; exit 1; }
        request "$2" "$3"
        ;;
    cache) show_cache "$2" ;;
    *) echo "Utilisation : $0 request <contenu> [utilisateur] | cache [site]" >&2; exit 1 ;;
esac
