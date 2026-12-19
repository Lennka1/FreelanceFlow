set -eu
cd "$HOME/FreelanceFlow"
python3.12 -m venv "$HOME/flowenv"
. "$HOME/flowenv/bin/activate"
pip install -q -r requirements.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput
python manage.py seed_demo
python manage.py check

