"""Anchor: mates in one if it can, otherwise grabs the most valuable piece it
can capture (no safety check), otherwise plays a random move."""

import random

import chess
from _uci import run

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
rng = random.Random()


def choose(board, moves):
    best, best_gain = [], 0
    for move in moves:
        board.push(move)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            return move
        gain = VALUES.get(board.piece_type_at(move.to_square), 0)
        if board.is_en_passant(move):
            gain = 1
        if move.promotion:
            gain += VALUES[move.promotion] - 1
        if gain > best_gain:
            best, best_gain = [move], gain
        elif gain == best_gain and gain > 0:
            best.append(move)
    return rng.choice(best) if best else rng.choice(moves)


if __name__ == "__main__":
    run("greedy-capture", choose)
