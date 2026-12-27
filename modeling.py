"""Field-level data model. A declared link is not evidence of value-level integrity."""

import json

import media
import store


def require(ok, message):
    if not ok:
        raise media.MediaError(message)


def attach(db, index):
    ids = [key for key, item in index.items() if item["kind"] == "dataset"]
    if not ids:
        return
    for key in ids:
        index[key]["links"] = []
    last = None
    for row in db.execute(
        """
        SELECT l.id,l.child,l.parent,l.cardinality,c.child_column,c.parent_column,c.child_type,c.parent_type
        FROM dataset_links l JOIN dataset_link_columns c ON c.link=l.id
        WHERE l.child IN (SELECT value FROM json_each(?))
        ORDER BY l.child,l.id,c.ordinal""",
        (json.dumps(ids),),
    ):
        if row[0] != last:
            last = row[0]
            link = {"id": last, "target": row[2], "cardinality": row[3], "pairs": []}
            index[row[1]]["links"].append(link)
        link["pairs"].append(list(row[4:]))


def columns(item):
    profile = json.loads(item["meta"].get("profile") or "{}")
    names = {c["name"]: c["type"] for c in profile.get("columns", [])}
    require(
        names and len(names) == len(profile["columns"]),
        "Profile the dataset with distinct column names first.",
    )
    return names


def validate(names, fields):
    require(
        isinstance(fields, list)
        and 1 <= len(fields) <= 3
        and all(
            isinstance(n, str)
            and n.strip()
            and len(n) <= 160
            and "\x00" not in n
            and n in names
            for n in fields
        )
        and len(set(fields)) == len(fields),
        "Select one to three different columns from each current profile.",
    )


def insert(db, child, parent, cardinality, pairs, now, key=None):
    signature = json.dumps(sorted((a, b) for a, b, _, _ in pairs))
    require(
        not db.execute(
            "SELECT 1 FROM dataset_links WHERE child=? AND parent=? AND signature=? AND id<>?",
            (child, parent, signature, key or 0),
        ).fetchone(),
        "This mapping already exists.",
    )
    if key is not None:
        db.execute(
            "UPDATE dataset_links SET parent=?,cardinality=?,signature=?,changed=? WHERE id=? AND child=?",
            (parent, cardinality, signature, now, key, child),
        )
        db.execute("DELETE FROM dataset_link_columns WHERE link=?", (key,))
    else:
        key = db.execute(
            "INSERT INTO dataset_links(child,parent,cardinality,signature,changed) VALUES(?,?,?,?,?)",
            (child, parent, cardinality, signature, now),
        ).lastrowid
    db.executemany(
        "INSERT INTO dataset_link_columns VALUES(?,?,?,?,?,?)",
        [(key, i, *pair) for i, pair in enumerate(pairs)],
    )
    return key


def command(db, space, data, now):
    from workspace import active_dataset, save

    sid = space["id"]
    require(type(data.get("id")) is int, "Choose a dataset.")
    item = active_dataset(db, sid, data["id"])
    if item["rev"] != data.get("rev"):
        raise store.Conflict
    changes = {"id": item["id"], "rev": item["rev"]}
    key = data.get("link")
    if data["op"] == "model-key":
        fields = data.get("columns")
        if fields != []:
            validate(columns(item), fields)
        changes["meta"] = {
            **item["meta"],
            "pk": ", ".join(fields),
            "pkFields": json.dumps(fields),
        }
    else:
        if key is not None:
            require(
                type(key) is int and any(x["id"] == key for x in item["links"]),
                "Select a relationship on this dataset.",
            )
        if data["op"] == "model-remove":
            require(key is not None, "Select a relationship.")
            db.execute(
                "DELETE FROM dataset_links WHERE id=? AND child=?", (key, item["id"])
            )
        else:
            require(type(data.get("target")) is int, "Choose a reference table.")
            parent = active_dataset(db, sid, data["target"])
            if parent["rev"] != data.get("targetRev"):
                raise store.Conflict
            require(
                item["project"] == parent["project"],
                "Select tables in the same project.",
            )
            cardinality = data.get("cardinality")
            require(cardinality in ("1:1", "N:1"), "Choose a supported cardinality.")
            a, b = columns(item), columns(parent)
            source, target = data.get("sourceColumns"), data.get("targetColumns")
            validate(a, source)
            validate(b, target)
            require(
                len(source) == len(target),
                "Pair every foreign key with a reference field.",
            )
            require(
                item["id"] != parent["id"] or set(source) != set(target),
                "Choose different columns for a self-reference.",
            )
            require(
                key is not None or len(item["links"]) < 50,
                "Use up to 50 relationships per dataset.",
            )
            pairs = [[s, t, a[s], b[t]] for s, t in zip(source, target, strict=True)]
            key = insert(db, item["id"], parent["id"], cardinality, pairs, now, key)
            if data.get("alsoDependency") is True:
                changes["deps"] = [*item["deps"], parent["id"]]
    save(db, space, changes, now)
    return {"id": item["id"], "link": key}


def duplicate(db, item, new_id, mapping, now):
    for link in item.get("links", []):
        target = link["target"]
        if target in mapping:
            insert(db, new_id, mapping[target], link["cardinality"], link["pairs"], now)
