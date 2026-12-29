#!/bin/bash
set -e # stop na prvoj gresci
cd "$(dirname "$0")" # radi iz bilo kog foldera

# pokrece hdfs komandu u namenode kontejneru
hdfs_dfs() {
    docker compose exec -T namenode hdfs dfs "$@"
}

# pravi foldere na hdfs-u ako ne postoje
hdfs_dfs -mkdir -p /raw/logs /raw/countries /raw/products

# isto radi za sva tri foldera
for folder in logs countries products; do
    sent=$(hdfs_dfs -ls -C /raw/$folder) # vraca putanje fajlova koji su vec tamo

    new=() # prazna lista

    # prolazi kroz fajlove na disku
    for path in data/out/$folder/*; do
        # uzima samo ime fajla, bez foldera
        name=$(basename "$path")
        # ako fajla nema na hdfs-u, dodaje ga u listu
        if ! grep -q "/$name$" <<< "$sent"; then
            new+=("/out/$folder/$name")
        fi
    done

    # salje sve nove odjednom, ako ih ima
    if [ ${#new[@]} -gt 0 ]; then
        hdfs_dfs -put "${new[@]}" /raw/$folder/
    fi

    echo "$folder: ${#new[@]}"
done