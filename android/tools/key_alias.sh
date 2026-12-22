#!/bin/bash
# The name of the one key in a keystore (password in KM_KEYSTORE_PASSWORD): Windows gives the key a name of its own.
set -euo pipefail
keytool -list -keystore "$1" -storepass:env KM_KEYSTORE_PASSWORD | sed -n 's/,.*PrivateKeyEntry.*//p' | head -n 1 | grep .
