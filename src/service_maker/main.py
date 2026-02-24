#!/usr/bin/env python3
import argparse
import logging
import sys
from pathlib import Path

import tomllib

import yaml

from service_maker import service_maker_logger


SERVICE_TEMPLATE = """\
[Unit]
Description={description}
After=network.target

[Service]
Type=oneshot
{user_line}ExecStart={exec_start}
"""

TIMER_TEMPLATE = """\
[Unit]
Description=Timer for {description}

[Timer]
OnCalendar={on_calendar}
Persistent=true

[Install]
WantedBy=timers.target
"""

STUB_YAML = """\
---
# script: my-script
# Required if more than one console script in pyproject.toml

# account: www-data
# Run as root if not specified

# Specify exactly one of period or time:
period: daily
# period: weekly

# time: 03:00
# Any systemd OnCalendar expression
...
"""


def load_config(yaml_path: Path) -> dict:
    with open(yaml_path) as f:
        return yaml.safe_load(f)


def load_pyproject(pyproject_path: Path) -> dict:
    with open(pyproject_path, 'rb') as f:
        return tomllib.load(f)


def main():
    logging.basicConfig()
    parser = argparse.ArgumentParser(
        description="Generate systemd service and timer from pyproject.toml",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument('yaml', type=Path, nargs='?', help="YAML configuration file")
    parser.add_argument('--stub', action='store_true',
                        help="Print an example YAML configuration and exit")
    parser.add_argument('--pyproject', type=Path, default=Path('pyproject.toml'),
                        help="Path to pyproject.toml")
    parser.add_argument('--output-dir', type=Path, default=Path('.'),
                        help="Directory to write generated service/timer files")
    parser.add_argument('-l', '--loglevel', default='WARN', help="Python logging level")

    args = parser.parse_args()
    service_maker_logger.setLevel(getattr(logging, args.loglevel))

    if args.stub:
        print(STUB_YAML, end='')
        sys.exit(0)

    if args.yaml is None:
        parser.error("yaml is required unless --stub is specified")

    config = load_config(args.yaml)
    pyproject = load_pyproject(args.pyproject)

    pyproject_dir = args.pyproject.resolve().parent
    scripts = pyproject.get('project', {}).get('scripts', {})

    if not scripts:
        print("No console scripts found in pyproject.toml", file=sys.stderr)
        sys.exit(1)

    script_name = config.get('script')
    if script_name is None:
        if len(scripts) == 1:
            script_name = next(iter(scripts))
        else:
            print(
                f"Multiple scripts found; specify 'script' in config: {list(scripts.keys())}",
                file=sys.stderr,
            )
            sys.exit(1)

    if script_name not in scripts:
        print(
            f"Script '{script_name}' not found in pyproject.toml scripts: {list(scripts.keys())}",
            file=sys.stderr,
        )
        sys.exit(1)

    exec_start = pyproject_dir / '.venv' / 'bin' / script_name

    project_name = pyproject.get('project', {}).get('name', 'service')
    description = f"{script_name} ({project_name})"

    account = config.get('account')
    user_line = f"User={account}\n" if account else ""

    period = config.get('period')
    time = config.get('time')

    if bool(period) == bool(time):
        print("Specify exactly one of 'period' or 'time' in config", file=sys.stderr)
        sys.exit(1)

    on_calendar = period if period else time

    service_content = SERVICE_TEMPLATE.format(
        description=description,
        user_line=user_line,
        exec_start=exec_start,
    )
    timer_content = TIMER_TEMPLATE.format(
        description=description,
        on_calendar=on_calendar,
    )

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    service_path = output_dir / f"{script_name}.service"
    timer_path = output_dir / f"{script_name}.timer"

    service_path.write_text(service_content)
    timer_path.write_text(timer_content)

    print(f"Generated {service_path}")
    print(f"Generated {timer_path}")


if __name__ == "__main__":
    main()
