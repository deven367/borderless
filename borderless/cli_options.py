"""Options shared by terminal and markdown evaluation commands."""

import click

from .llm_review import PROVIDERS


def common_options(command):
    for option in reversed((
        click.option("-p", "--profile", default="profile.yaml",
                     type=click.Path(dir_okay=False), help="Path to profile YAML file."),
        click.option("--review", is_flag=True,
                     help="Send the full profile and evaluation to the selected LLM provider. "
                          "Requires borderless[review] and a provider API key."),
        click.option("--provider", type=click.Choice(PROVIDERS, case_sensitive=False),
                     default="openrouter", help="LLM provider for --review."),
        click.option("--model", default=None, help="Override the default model for --review."),
    )):
        command = option(command)
    return command
