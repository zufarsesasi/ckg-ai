Put the SIMPUS SSO public key here as `simpus_sso_public.pem` (the public half of the key pair whose private
half is SIDAK-BE `application/config/ckg_sso_private.pem`). Mounted read-only into the backend container at
`/app/sso` (docker-compose.yml). The `.pem` is gitignored: each environment has its own key pair.
