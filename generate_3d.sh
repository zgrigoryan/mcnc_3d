for b in *.block; do
  base="${b%.block}"
  nets="${base}.nets"
  args=(--blocks "$b" --tiers 3 --emit-3d-blocks)
  if [[ -f "$nets" ]]; then
    args+=(--nets "$nets")
  fi
  ./mcnc_3d_assign.py "${args[@]}"
done
