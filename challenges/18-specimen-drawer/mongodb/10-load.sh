# Sourced by the entrypoint of the image, while the server only listens locally.
for name in specimens drawers loans photos; do
  mongoimport --quiet --db museum --collection "$name" --file "/collection/$name.json"
done

# This is the only account, so nobody can change the data.
mongosh --quiet museum <<'JS'
db.adminCommand({setClusterParameter: {defaultMaxTimeMS: {readOperations: 10000}}})
db.createUser({user: "guest", pwd: "drawer", roles: ["read"]})
JS
