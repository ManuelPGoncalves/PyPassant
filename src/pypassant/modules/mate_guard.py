"""Don't walk into a mate in one.

The arbiter scores a move by what it wins and what it loses on the next move,
but it cannot see the opponent's replies. A move that lets the opponent give a
check we cannot answer looks as good as any other. This rule checks each of our
moves with static patterns on the position after it: can an opponent piece
reach a square from which it gives check, while our king has no flight square,
no piece of ours can take the checker and no piece can block it?

Moves that allow such a check get no bonus. If at least one move does, every
other legal move gets the same large bonus, so the arbiter chooses among the
safe moves. If every move allows it, or none does, this rule says nothing.
"""

import chess

from pypassant.modules._helpers import center_distance
from pypassant.runtime.protocol import Proposal

LANE = "defense"

#: Bonus for every move that does not allow the mate. Bigger than any capture,
#: so the arbiter avoids a mate threat even at the cost of a queen.
SAFE_BONUS = 2000

ALL_TYPES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
CHECKING_TYPES = (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.PAWN)
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)


def _attacks(piece_type, color, square, occupied):
    """Bitboard of the squares a piece of this kind and color on `square` attacks."""
    if piece_type == chess.PAWN:
        return chess.BB_PAWN_ATTACKS[color][square]
    if piece_type == chess.KNIGHT:
        return chess.BB_KNIGHT_ATTACKS[square]
    attacks = 0
    if piece_type in (chess.BISHOP, chess.QUEEN):
        attacks |= chess.BB_DIAG_ATTACKS[square][chess.BB_DIAG_MASKS[square] & occupied]
    if piece_type in (chess.ROOK, chess.QUEEN):
        attacks |= chess.BB_RANK_ATTACKS[square][chess.BB_RANK_MASKS[square] & occupied]
        attacks |= chess.BB_FILE_ATTACKS[square][chess.BB_FILE_MASKS[square] & occupied]
    return attacks


def _destinations(after, them, piece_type, square, occupied):
    """Squares an opponent piece on `square` could move to (pins ignored)."""
    if piece_type == chess.PAWN:
        ours = int(after.occupied_by(not them))
        forward = square + 8 if them == chess.WHITE else square - 8
        push = 0 if occupied & chess.BB_SQUARES[forward] else chess.BB_SQUARES[forward]
        return (chess.BB_PAWN_ATTACKS[them][square] & ours) | push
    theirs = int(after.occupied_by(them))
    return _attacks(piece_type, them, square, occupied) & ~theirs


def _attack_map(after, color, occupied, skip=0, with_king=True):
    """Bitboard of every square `color` attacks, given the board `occupied`.

    The piece on the square `skip` (a bitboard) is left out: it is the piece that
    is moving, so the squares it attacks today do not count.
    """
    total = 0
    for piece_type in ALL_TYPES:
        if piece_type == chess.KING and not with_king:
            continue
        for square in after.pieces(piece_type, color):
            if chess.BB_SQUARES[square] & skip:
                continue
            total |= _attacks(piece_type, color, square, occupied)
    return total


def _check_cannot_be_met(after, us, king, source, checker, piece_type, occupied):
    """True if a check from `checker` (moved from `source`) leaves us no answer.

    `occupied` is the board after the check is played. Static only: no replies
    are generated.
    """
    them = not us
    king_bb = chess.BB_SQUARES[king]
    checker_bb = chess.BB_SQUARES[checker]
    # Taking the checker: any piece of ours other than the king. The king
    # taking it is covered by the flight squares below.
    ours = _attack_map(after, us, occupied, with_king=False)
    if ours & checker_bb:
        return False
    # Blocking a slider's check: any of our pieces that can reach the line.
    if piece_type in SLIDERS and ours & chess.between(checker, king):
        return False
    # Flight squares: next to the king, not occupied by us (except the checker's
    # square, which the king may take), and not covered by the opponent once the
    # king has stepped off the line. Taking the king out of the occupancy makes
    # squares behind it count as covered (x-ray).
    board_without_king = occupied & ~king_bb
    theirs = _attack_map(after, them, board_without_king, skip=source)
    theirs |= _attacks(piece_type, them, checker, board_without_king)
    our_pieces = int(after.occupied_by(us)) & ~checker_bb
    for flight in chess.SquareSet(chess.BB_KING_ATTACKS[king] & ~our_pieces):
        if not theirs & chess.BB_SQUARES[flight]:
            return False
    return True


def _allows_mate(after, us):
    """True if, in `after` (opponent to move), the opponent has a check on our
    king that we cannot answer. A position where the opponent is already in
    check is not considered: it has to answer our check first."""
    them = not us
    king = after.king(us)
    if king is None or after.is_check():
        return False
    occupied = int(after.occupied_by(us) | after.occupied_by(them))
    for piece_type in CHECKING_TYPES:
        # Squares from which a piece of this kind would give check to our king.
        check_squares = _attacks(piece_type, us, king, occupied)
        for square in after.pieces(piece_type, them):
            reach = _destinations(after, them, piece_type, square, occupied)
            for dest in chess.SquareSet(reach & check_squares):
                source = chess.BB_SQUARES[square]
                occupied_after = (occupied & ~source) | chess.BB_SQUARES[dest]
                attacks_king = _attacks(piece_type, them, dest, occupied_after)
                if not attacks_king & chess.BB_SQUARES[king]:
                    continue
                if _check_cannot_be_met(after, us, king, source, dest, piece_type, occupied_after):
                    return True
    return False


def propose(view):
    us = view.turn
    safe, unsafe = [], 0
    for move in view.legal_moves:
        if _allows_mate(view.after(move), us):
            unsafe += 1
        else:
            safe.append(move)
    if unsafe == 0 or not safe:
        return
    for move in safe:
        # A small centre bonus keeps quiet safe moves in a sensible order, as the
        # fallback does (the king and queen get none).
        piece = view.piece_type_at(move.from_square)
        centre = 0
        if piece not in (chess.KING, chess.QUEEN):
            centre = max(0, center_distance(move.from_square) - center_distance(move.to_square))
        yield Proposal(move, SAFE_BONUS + centre, f"{view.san(move)} does not allow a mate in one")
