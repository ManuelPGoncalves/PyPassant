"""Anchor: plays a uniformly random legal move."""

import random

from _uci import run

rng = random.Random()


def choose(board, moves):
    return rng.choice(moves)


if __name__ == "__main__":
    run("random-mover", choose)
