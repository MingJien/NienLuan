#!/usr/bin/env bash
cd "$(dirname "$0")/../frontend"
python3 -m http.server 5173 --bind 127.0.0.1
