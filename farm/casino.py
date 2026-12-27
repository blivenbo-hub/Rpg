# backend/casino.py
import random

SUITS = {
    "spades": "S",
    "hearts": "H",
    "diamonds": "D",
    "clubs": "C",
}
SUIT_LABELS = {"S": "Spades", "H": "Hearts", "D": "Diamonds", "C": "Clubs"}
RANKS = ["A", "K", "Q", "J", "10", "9", "8", "7", "6", "5", "4", "3", "2"]

STANDARD_DECK = [f"{r}{s}" for s in ("S", "H", "D", "C") for r in RANKS]
FARO_DECK = STANDARD_DECK + ["JOKER", "JOKER"]

RED_NUMBERS = {1, 3, 5, 7, 9, 12, 14, 16, 18, 19, 21, 23, 25, 27, 30, 32, 34, 36}
BLACK_NUMBERS = {2, 4, 6, 8, 10, 11, 13, 15, 17, 20, 22, 24, 26, 28, 29, 31, 33, 35}


def format_card(code):
    if code == "JOKER":
        return "Joker"
    return f"{code[:-1]} of {SUIT_LABELS[code[-1]]}"


class CasinoBackend:
    UNLOCK_LEVEL = 10

    def __init__(self, get_gold, set_gold, get_farm_level, save_game):
        self.get_gold = get_gold
        self.set_gold = set_gold
        self.get_farm_level = get_farm_level
        self.save_game = save_game

        self.casino_level = 1
        self.total_won = 0
        self.next_level_goal = 500
        self.roulette_bets = []

    # --- Save / Load Integration ---
    def to_dict(self):
        return {
            "casino_level": self.casino_level,
            "total_won": self.total_won,
            "next_level_goal": self.next_level_goal,
        }

    def load_dict(self, data):
        if not data:
            return
        self.casino_level = int(data.get("casino_level", 1))
        self.total_won = int(data.get("total_won", 0))
        self.next_level_goal = int(data.get("next_level_goal", 500))

    # --- Unlock & Progression Helpers ---
    def is_unlocked(self):
        return int(self.get_farm_level()) >= self.UNLOCK_LEVEL

    def get_status(self):
        return {
            "unlocked": self.is_unlocked(),
            "unlock_level": self.UNLOCK_LEVEL,
            "farm_level": int(self.get_farm_level()),
            "gold": int(self.get_gold()),
            "casino_level": self.casino_level,
            "total_won": self.total_won,
            "next_level_goal": self.next_level_goal,
        }

    def _validate_wager(self, raw_wager):
        if not self.is_unlocked():
            return None, f"Locked! Reach Farm Level {self.UNLOCK_LEVEL} to play."
        try:
            wager = int(raw_wager)
        except (TypeError, ValueError):
            return None, "Wager must be a whole number."
        gold = int(self.get_gold())
        if wager <= 0:
            return None, "Wager must be greater than 0."
        if wager > gold:
            return None, "Not enough gold."
        return wager, None

    def _award_winnings(self, win):
        win = int(win)
        self.set_gold(int(self.get_gold()) + win)
        self.total_won += win
        leveled_up = False
        while self.total_won >= self.next_level_goal:
            self.casino_level += 1
            self.next_level_goal += 500
            leveled_up = True
        self.save_game()
        return leveled_up

    # --- 1. SWEAT ---
    def play_sweat(self, raw_bet, raw_wager):
        wager, err = self._validate_wager(raw_wager)
        if err:
            return {"ok": False, "message": err}
        try:
            bet = int(raw_bet)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Pick a whole number from 2 to 12."}

        if not (2 <= bet <= 12):
            return {"ok": False, "message": "Number must be between 2 and 12."}

        self.set_gold(int(self.get_gold()) - wager)
        d1, d2 = random.randint(1, 6), random.randint(1, 6)
        total = d1 + d2

        payouts = {2: 34, 12: 34, 3: 16, 11: 16, 4: 10, 10: 10, 5: 7, 9: 7, 6: 5, 8: 5, 7: 4}
        if total == bet:
            win = payouts[total] * wager
            leveled = self._award_winnings(win)
            msg = f"Rolled {d1} + {d2} = {total}. You won {win} gold!"
            if leveled:
                msg += f" Level Up: Casino Level {self.casino_level}!"
            return {"ok": True, "won": True, "payout": win, "message": msg}

        self.save_game()
        return {
            "ok": True,
            "won": False,
            "payout": 0,
            "message": f"Rolled {d1} + {d2} = {total}. You lost {wager} gold.",
        }

    # --- 2. FARO ---
    def play_faro(self, bet_type, selection, raw_wager):
        wager, err = self._validate_wager(raw_wager)
        if err:
            return {"ok": False, "message": err}

        bet_type = str(bet_type).strip().lower()
        sel = str(selection).strip()

        if bet_type in ("suit", "suite"):
            suit_code = SUITS.get(sel.lower(), sel.upper())
            if suit_code not in SUIT_LABELS:
                return {"ok": False, "message": "Pick Spades, Hearts, Diamonds, or Clubs."}
            mult = 4
            matcher = lambda c: c != "JOKER" and c.endswith(suit_code)

        elif bet_type == "value":
            rank = sel.upper()
            if rank not in RANKS:
                return {"ok": False, "message": "Pick a card value (A, K, Q, J, 10-2)."}
            mult = 4
            matcher = lambda c: c != "JOKER" and c[:-1] == rank

        elif bet_type == "card":
            card_code = sel.upper()
            if card_code not in STANDARD_DECK:
                return {"ok": False, "message": "Use format like AS, 10H, KD, 2C."}
            mult = 50
            matcher = lambda c: c == card_code

        else:
            return {"ok": False, "message": "Choose Suit, Value, or Card."}

        self.set_gold(int(self.get_gold()) - wager)
        draw = random.choice(FARO_DECK)
        drawn_label = format_card(draw)

        if matcher(draw):
            win = mult * wager
            leveled = self._award_winnings(win)
            msg = f"Dealer drew {drawn_label}. You won {win} gold!"
            if leveled:
                msg += f" Level Up: Casino Level {self.casino_level}!"
            return {"ok": True, "won": True, "payout": win, "message": msg}

        self.save_game()
        return {
            "ok": True,
            "won": False,
            "payout": 0,
            "message": f"Dealer drew {drawn_label}. No match (-{wager} gold).",
        }

    # --- 3. ROULETTE ---
    def place_roulette_bet(self, bet_type, selection, raw_wager):
        wager, err = self._validate_wager(raw_wager)
        if err:
            return {"ok": False, "message": err}

        btype = str(bet_type).strip().lower()
        sel = str(selection).strip().lower()
        covered = set()
        label = ""

        try:
            if btype == "color":
                if sel == "red":
                    covered, label = RED_NUMBERS, "Red"
                elif sel == "black":
                    covered, label = BLACK_NUMBERS, "Black"
            elif btype == "parity":
                if sel == "even":
                    covered, label = {n for n in range(1, 37) if n % 2 == 0}, "Even"
                elif sel == "odd":
                    covered, label = {n for n in range(1, 37) if n % 2 == 1}, "Odd"
            elif btype == "half":
                if sel == "low":
                    covered, label = set(range(1, 19)), "Low (1-18)"
                elif sel == "high":
                    covered, label = set(range(19, 37)), "High (19-36)"
            elif btype == "dozen":
                if sel in ("1", "1st"):
                    covered, label = set(range(1, 13)), "1st Dozen"
                elif sel in ("2", "2nd"):
                    covered, label = set(range(13, 25)), "2nd Dozen"
                elif sel in ("3", "3rd"):
                    covered, label = set(range(25, 37)), "3rd Dozen"
            elif btype == "column":
                if sel in ("1", "col1"):
                    covered, label = {n for n in range(1, 37) if n % 3 == 1}, "Column 1"
                elif sel in ("2", "col2"):
                    covered, label = {n for n in range(1, 37) if n % 3 == 2}, "Column 2"
                elif sel in ("3", "col3"):
                    covered, label = {n for n in range(1, 37) if n % 3 == 0}, "Column 3"
            elif btype == "line":
                row = int(sel)
                if 1 <= row <= 11:
                    start = (row - 1) * 3 + 1
                    covered, label = set(range(start, start + 6)), f"Line ({start}-{start + 5})"
            elif btype == "corner":
                tl = int(sel)
                if 1 <= tl <= 32 and tl % 3 != 0:
                    covered, label = {tl, tl + 1, tl + 3, tl + 4}, f"Corner ({tl})"
            elif btype == "street":
                row = int(sel)
                if 1 <= row <= 12:
                    start = (row - 1) * 3 + 1
                    covered, label = {start, start + 1, start + 2}, f"Street ({start}-{start + 2})"
            elif btype == "split":
                a, b = [int(x.strip()) for x in sel.split(",")]
                if a != b and 0 <= a <= 36 and 0 <= b <= 36:
                    low, high = min(a, b), max(a, b)
                    valid_zero = (0 in (a, b)) and ({a, b} in ({0, 1}, {0, 2}, {0, 3}))
                    same_row = (low > 0) and (high - low == 1) and ((low - 1) // 3 == (high - 1) // 3)
                    same_col = (low > 0) and (high - low == 3)
                    if valid_zero or same_row or same_col:
                        covered, label = {a, b}, f"Split ({a},{b})"
            elif btype == "straight":
                num = int(sel)
                if 0 <= num <= 36:
                    covered, label = {num}, f"Straight ({num})"
        except ValueError:
            pass

        if not covered:
            return {"ok": False, "message": "Invalid roulette bet or selection."}

        mult = 36 // len(covered)
        self.set_gold(int(self.get_gold()) - wager)
        self.roulette_bets.append({"label": label, "numbers": covered, "wager": wager, "mult": mult})
        self.save_game()
        return {"ok": True, "message": f"Bet placed: {wager}g on {label} ({mult}x)."}

    def clear_roulette_bets(self):
        refund = sum(b["wager"] for b in self.roulette_bets)
        self.roulette_bets.clear()
        if refund > 0:
            self.set_gold(int(self.get_gold()) + refund)
            self.save_game()
        return {"ok": True, "message": f"Cleared bets. Refunded {refund} gold."}

    def spin_roulette(self):
        if not self.is_unlocked():
            return {"ok": False, "message": f"Locked until Farm Level {self.UNLOCK_LEVEL}."}
        if not self.roulette_bets:
            return {"ok": False, "message": "Place at least one bet before spinning."}

        result = random.randint(0, 36)
        color = "Green" if result == 0 else ("Red" if result in RED_NUMBERS else "Black")
        total_win = 0
        lines = [f"Ball landed on {result} ({color})!"]

        for bet in self.roulette_bets:
            if result in bet["numbers"]:
                payout = bet["wager"] * bet["mult"]
                total_win += payout
                lines.append(f"HIT: {bet['label']} +{payout}g")
            else:
                lines.append(f"Miss: {bet['label']} (-{bet['wager']}g)")

        self.roulette_bets.clear()

        if total_win > 0:
            leveled = self._award_winnings(total_win)
            lines.append(f"Total Won: {total_win} gold!")
            if leveled:
                lines.append(f"Level Up: Casino Level {self.casino_level}!")
        else:
            self.save_game()

        return {"ok": True, "won": total_win > 0, "payout": total_win, "message": "\n".join(lines)}

    # --- 4. BACCARAT ---
    @staticmethod
    def _bacc_val(card):
        rank = card[:-1]
        if rank == "A":
            return 1
        if rank in ("10", "J", "Q", "K"):
            return 0
        return int(rank)

    def play_baccarat(self, side, raw_wager):
        wager, err = self._validate_wager(raw_wager)
        if err:
            return {"ok": False, "message": err}

        side = str(side).strip().lower()
        if side not in ("player", "banker", "tie"):
            return {"ok": False, "message": "Choose Player, Banker, or Tie."}

        self.set_gold(int(self.get_gold()) - wager)

        shoe = STANDARD_DECK * 8
        random.shuffle(shoe)
        p_hand = [shoe.pop(), shoe.pop()]
        b_hand = [shoe.pop(), shoe.pop()]

        p_tot = sum(self._bacc_val(c) for c in p_hand) % 10
        b_tot = sum(self._bacc_val(c) for c in b_hand) % 10

        if p_tot < 8 and b_tot < 8:
            p_third_val = None
            if p_tot <= 5:
                p3 = shoe.pop()
                p_hand.append(p3)
                p_third_val = self._bacc_val(p3)
                p_tot = sum(self._bacc_val(c) for c in p_hand) % 10

            b_draws = False
            if p_third_val is None:
                b_draws = b_tot <= 5
            elif b_tot <= 2:
                b_draws = True
            elif b_tot == 3:
                b_draws = p_third_val != 8
            elif b_tot == 4:
                b_draws = p_third_val in (2, 3, 4, 5, 6, 7)
            elif b_tot == 5:
                b_draws = p_third_val in (4, 5, 6, 7)
            elif b_tot == 6:
                b_draws = p_third_val in (6, 7)

            if b_draws:
                b_hand.append(shoe.pop())
                b_tot = sum(self._bacc_val(c) for c in b_hand) % 10

        outcome = "player" if p_tot > b_tot else ("banker" if b_tot > p_tot else "tie")
        summary = f"Player: {p_tot} ({', '.join(p_hand)}) | Banker: {b_tot} ({', '.join(b_hand)})."

        if side == outcome:
            if side == "banker" and b_tot == 6 and len(b_hand) == 3:
                self.set_gold(int(self.get_gold()) + wager)
                self.save_game()
                return {"ok": True, "won": False, "payout": wager, "message": f"{summary} Push on Banker 3-card 6."}
            win = (10 if side == "tie" else 2) * wager
            leveled = self._award_winnings(win)
            msg = f"{summary} You won {win} gold!"
            if leveled:
                msg += f" Level Up: Casino Level {self.casino_level}!"
            return {"ok": True, "won": True, "payout": win, "message": msg}

        if outcome == "tie" and side in ("player", "banker"):
            self.set_gold(int(self.get_gold()) + wager)
            self.save_game()
            return {"ok": True, "won": False, "payout": wager, "message": f"{summary} Tie push! Wager returned."}

        self.save_game()
        return {"ok": True, "won": False, "payout": 0, "message": f"{summary} You lost {wager} gold."}

