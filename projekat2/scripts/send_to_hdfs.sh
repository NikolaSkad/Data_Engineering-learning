#!/bin/bash
# salje nove fajlove na hdfs, npr: send_to_hdfs.sh logs
set -e # stop na prvoj gresci
cd "$(dirname "$0")/.." # radi iz bilo kog foldera

# prolazi kroz foldere koje dobije kao argumente
for folder in "$@"; do
    # pravi folder na hdfs-u ako ne postoji
    hdfs dfs -mkdir -p /raw/$folder
    sent=$(hdfs dfs -ls -C /raw/$folder) # vraca putanje fajlova koji su vec tamo

    new=() # prazna lista

    # prolazi kroz fajlove na disku
    for path in data/out/$folder/*; do
        # uzima samo ime fajla, bez foldera
        name=$(basename "$path")
        # ako fajla nema na hdfs-u, dodaje ga u listu
        if ! grep -q "/$name$" <<< "$sent"; then
            new+=("$path")
        fi
    done

    # salje sve nove odjednom, ako ih ima
    if [ ${#new[@]} -gt 0 ]; then
        hdfs dfs -put "${new[@]}" /raw/$folder/
    fi

    echo "$folder: ${#new[@]}"
done
