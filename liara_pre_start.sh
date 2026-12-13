#!/bin/sh
set -e

python manage.py migrate_release
