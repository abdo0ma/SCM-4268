# Sourced from the selected Git snapshot by pipeline.sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -q -r requirements.txt
JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
export JWT_SECRET
python -m pytest -vs
echo "Preparing both images at $TAG"
command -v docker || { echo "STOP: Docker is unavailable. Images and cluster stages did not run."; exit 1; }
docker compose build
containers=yes
docker compose up -d
probe() {
  export BASE_URL=http://127.0.0.1:18068
  curl --retry-all-errors --retry 15 --retry-delay 1 --retry-connrefused -fsS "$BASE_URL/openapi.json" -o /dev/null
  python smoke.py
}
echo "Compose integration"
probe
docker compose down
containers=""
cluster=scm-4268
if ! kind get clusters | grep -Fxq "$cluster"; then
  kind create cluster --name "$cluster"
fi
kind load docker-image "scm-4268-booking:$TAG" "scm-4268-capacity:$TAG" --name "$cluster"
k() { kubectl --context "kind-$cluster" -n scm-4268 "$@"; }
kubectl --context "kind-$cluster" apply -f k8s/namespace.yaml
printf %s "$JWT_SECRET" | k create secret generic booking-auth --from-file=JWT_SECRET=/dev/stdin --dry-run=client -o yaml | k apply -f -
for service in capacity booking; do
  sed "s/:v1$/:$TAG/" "k8s/$service.yaml" | k apply -f -
  k rollout status deployment/"$service" --timeout=120s
done
# Refresh both in-memory processes even on a rerun with the same tag.
k rollout restart deployment/capacity deployment/booking
for service in capacity booking; do k rollout status deployment/"$service" --timeout=120s; done
k get pods -o wide
cluster_probe() {
  kubectl --context "kind-$cluster" -n scm-4268 port-forward service/booking 18068:8000 >forward.log 2>&1 &
  forward=$!
  probe
  kill "$forward"
  wait "$forward" || true
  forward=""
}
echo "Cluster integration"
cluster_probe
before=$(k get pods -l app=booking -o jsonpath='{.items[0].metadata.uid}')
k rollout restart deployment/booking
k rollout status deployment/booking --timeout=120s
after=$(k get pods -l app=booking -o jsonpath='{.items[0].metadata.uid}')
echo "Booking pod replaced $before -> $after"
[[ -n "$after" && "$before" != "$after" ]]
k get pods -o wide
cluster_probe
echo "Pipeline passed"
