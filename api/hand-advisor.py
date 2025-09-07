from http.server import BaseHTTPRequestHandler
import json
from supabase import create_client
import os
from flask import Flask, request, jsonify
from flask_cors import CORS
import random
import math

# Load GTO chart at module level
with open(os.path.join(os.path.dirname(__file__), 'gto_preflop_ranges.json'), 'r') as f:
    GTO_RANGES = json.load(f)

# Supabase configuration
SUPABASE_URL = "https://bgfklxuguctbtuuypcxf.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImJnZmtseHVndWN0YnR1dXlwY3hmIiwicm9sZSI6InNlcnZpY2Vfcm9sZSIsImlhdCI6MTc1MjAwMDI0MCwiZXhwIjoyMDY3NTc2MjQwfQ.CNo8YWq0VqmQ4eoZQLDBkrs0D7h-MPg_A232oanNGSQ"

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

app = Flask(__name__)
CORS(app)

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        
        response = {
            "message": "Advanced Poker Hand Advisor API",
            "status": "ready",
            "endpoints": {
                "POST /api/hand-advisor": "Get advanced hand advice with percentages",
                "POST /api/quiz": "Get quiz question",
                "POST /api/session": "Save session data"
            }
        }
        
        self.wfile.write(json.dumps(response).encode())
    
    def do_POST(self):
        if self.path == '/api/hand-advisor':
            self.handle_hand_advisor()
        elif self.path == '/api/quiz':
            self.handle_quiz()
        elif self.path == '/api/session':
            self.handle_session()
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def handle_hand_advisor(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data.decode('utf-8'))
        
        max_type = data.get('max_type', '6max')
        position = data.get('position', '')
        hole_cards = data.get('hole_cards', [])
        game_stage = data.get('game_stage', 'preflop')
        seat_actions = data.get('seat_actions', {})
        preflop_actions = data.get('preflop_actions', [])

        # Only support preflop for now
        if game_stage != 'preflop' or len(hole_cards) != 2 or not position:
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({
                'actions': [
                    {'action': 'Fold', 'percentage': 100, 'explanation': 'No chart data for this scenario'}
                ],
                'confidence': 1.0,
                'explanation': 'No chart data for this scenario',
                'range_notes': ''
            }).encode())
            return

        # Convert hole cards to chart key (e.g., AKs, QJo, 99)
        def hand_to_key(card1, card2):
            r1, s1 = card1[0], card1[1]
            r2, s2 = card2[0], card2[1]
            if r1 == r2:
                return r1 + r2  # e.g., 'AA'
            elif s1 == s2:
                return ''.join(sorted([r1, r2], reverse=True)) + 's'  # e.g., 'AKs'
            else:
                return ''.join(sorted([r1, r2], reverse=True)) + 'o'  # e.g., 'AKo'

        hand_key = hand_to_key(hole_cards[0], hole_cards[1])
        chart = GTO_RANGES.get(max_type, {}).get(position, {})
        hand_entry = chart.get(hand_key)

        if not hand_entry:
            response = {
                'actions': [
                    {'action': 'Fold', 'percentage': 100, 'explanation': 'Not in chart for this position'}
                ],
                'confidence': 1.0,
                'explanation': f'Not in chart for {position} ({max_type})',
                'range_notes': f'{hand_key} in {position} ({max_type})'
            }
        else:
            # Determine the scenario based on previous actions
            scenario = 'open'  # default
            if preflop_actions:
                last_action = preflop_actions[-1]
                if last_action.get('action') in ['Raise', '3-bet']:
                    scenario = 'vs_raise'
            
            if scenario == 'open' and 'open' in hand_entry:
                pct = hand_entry['open']
                if pct > 0:
                    actions = [
                        {'action': 'Open-raise', 'percentage': pct, 'explanation': 'Open-raise this hand from this position'},
                        {'action': 'Fold', 'percentage': 100 - pct, 'explanation': 'Fold this hand the rest of the time'}
                    ]
                else:
                    actions = [
                        {'action': 'Fold', 'percentage': 100, 'explanation': 'Fold this hand from this position'}
                    ]
                response = {
                    'actions': actions,
                    'confidence': 1.0,
                    'explanation': f'Upswing Poker {max_type} open-raise chart',
                    'range_notes': f'{hand_key} in {position} ({max_type})'
                }
            elif scenario == 'vs_raise' and 'vs_raise' in hand_entry:
                vs_raise = hand_entry['vs_raise']
                actions = []
                if vs_raise.get('call', 0) > 0:
                    actions.append({
                        'action': 'Call', 
                        'percentage': vs_raise['call'], 
                        'explanation': 'Call the raise with this hand'
                    })
                if vs_raise.get('3bet', 0) > 0:
                    actions.append({
                        'action': '3-bet', 
                        'percentage': vs_raise['3bet'], 
                        'explanation': '3-bet for value with this hand'
                    })
                if vs_raise.get('fold', 0) > 0:
                    actions.append({
                        'action': 'Fold', 
                        'percentage': vs_raise['fold'], 
                        'explanation': 'Fold to the raise with this hand'
                    })
                
                if not actions:
                    actions = [{'action': 'Fold', 'percentage': 100, 'explanation': 'Fold to the raise'}]
                
                response = {
                    'actions': actions,
                    'confidence': 1.0,
                    'explanation': f'Upswing Poker {max_type} facing-raise chart',
                    'range_notes': f'{hand_key} in {position} vs raise ({max_type})'
                }
            else:
                response = {
                    'actions': [
                        {'action': 'Fold', 'percentage': 100, 'explanation': 'No chart data for this scenario'}
                    ],
                    'confidence': 1.0,
                    'explanation': f'No chart data for {scenario} scenario',
                    'range_notes': f'{hand_key} in {position} ({max_type})'
                }

        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(response).encode())
    
    def get_advanced_hand_advice(self, game_stage, hole_cards, community_cards, position, action, stack_size, pot_size):
        """Get advanced GTO advice with percentage-based recommendations"""
        
        if len(hole_cards) != 2:
            return {
                "actions": [{"action": "Error", "percentage": 100, "explanation": "Invalid hand - need exactly 2 hole cards"}],
                "confidence": 0,
                "explanation": "Invalid input",
                "range_notes": "Please provide exactly 2 hole cards"
            }
        
        # Preflop scenarios
        if game_stage == 'preflop':
            return self.get_preflop_advice(hole_cards, position, action, stack_size)
        
        # Postflop scenarios
        elif game_stage in ['flop', 'turn', 'river']:
            return self.get_postflop_advice(hole_cards, community_cards, position, action, stack_size, pot_size, game_stage)
        
        else:
            return {
                "actions": [{"action": "Error", "percentage": 100, "explanation": "Invalid game stage"}],
                "confidence": 0,
                "explanation": "Invalid game stage",
                "range_notes": "Please select a valid game stage"
            }
    
    def get_preflop_advice(self, hole_cards, position, action, stack_size):
        """Get preflop GTO advice based on position and hand strength"""
        
        # Simple hand strength evaluation
        hand_strength = self.evaluate_hand_strength(hole_cards)
        
        # Position-based adjustments
        if position in ['UTG', 'UTG+1']:
            if hand_strength == 'premium':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 80, "explanation": "Premium hand, standard raise for value"},
                        {"action": "3-bet", "percentage": 20, "explanation": "Can 3-bet for value against loose opponents"}
                    ],
                    "confidence": 0.9,
                    "explanation": "Premium hands should almost always raise from early position",
                    "range_notes": "Top 5% of hands for UTG/UTG+1"
                }
            elif hand_strength == 'strong':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 70, "explanation": "Strong hand, raise for value"},
                        {"action": "Fold", "percentage": 30, "explanation": "Can fold against tight opponents"}
                    ],
                    "confidence": 0.8,
                    "explanation": "Strong hands should usually raise from early position",
                    "range_notes": "Top 15% of hands for UTG/UTG+1"
                }
            else:
                return {
                    "actions": [
                        {"action": "Fold", "percentage": 90, "explanation": "Weak hand, fold from early position"},
                        {"action": "Raise", "percentage": 10, "explanation": "Can raise as a bluff against weak opponents"}
                    ],
                    "confidence": 0.85,
                    "explanation": "Weak hands should usually fold from early position",
                    "range_notes": "Bottom 85% of hands for UTG/UTG+1"
                }
        
        elif position in ['MP', 'MP+1']:
            if hand_strength == 'premium':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 85, "explanation": "Premium hand, raise for value"},
                        {"action": "3-bet", "percentage": 15, "explanation": "Can 3-bet for value"}
                    ],
                    "confidence": 0.9,
                    "explanation": "Premium hands should raise from middle position",
                    "range_notes": "Top 8% of hands for MP"
                }
            elif hand_strength == 'strong':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 75, "explanation": "Strong hand, raise for value"},
                        {"action": "Call", "percentage": 20, "explanation": "Can call if there's already action"},
                        {"action": "Fold", "percentage": 5, "explanation": "Rarely fold strong hands"}
                    ],
                    "confidence": 0.8,
                    "explanation": "Strong hands should usually raise from middle position",
                    "range_notes": "Top 20% of hands for MP"
                }
            else:
                return {
                    "actions": [
                        {"action": "Fold", "percentage": 70, "explanation": "Weak hand, usually fold"},
                        {"action": "Raise", "percentage": 25, "explanation": "Can raise as a bluff"},
                        {"action": "Call", "percentage": 5, "explanation": "Rarely call with weak hands"}
                    ],
                    "confidence": 0.75,
                    "explanation": "Weak hands should usually fold from middle position",
                    "range_notes": "Bottom 80% of hands for MP"
                }
        
        elif position in ['CO', 'BTN']:
            if hand_strength == 'premium':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 90, "explanation": "Premium hand, raise for value"},
                        {"action": "3-bet", "percentage": 10, "explanation": "Can 3-bet for value"}
                    ],
                    "confidence": 0.95,
                    "explanation": "Premium hands should almost always raise from late position",
                    "range_notes": "Top 12% of hands for late position"
                }
            elif hand_strength == 'strong':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 80, "explanation": "Strong hand, raise for value"},
                        {"action": "Call", "percentage": 15, "explanation": "Can call if there's action"},
                        {"action": "Fold", "percentage": 5, "explanation": "Rarely fold"}
                    ],
                    "confidence": 0.85,
                    "explanation": "Strong hands should usually raise from late position",
                    "range_notes": "Top 30% of hands for late position"
                }
            else:
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 60, "explanation": "Can raise as a bluff or for value"},
                        {"action": "Fold", "percentage": 30, "explanation": "Can fold against strong opponents"},
                        {"action": "Call", "percentage": 10, "explanation": "Can call with some hands"}
                    ],
                    "confidence": 0.7,
                    "explanation": "Late position allows for wider ranges",
                    "range_notes": "Top 50% of hands for late position"
                }
        
        elif position in ['SB', 'BB']:
            if hand_strength == 'premium':
                return {
                    "actions": [
                        {"action": "Raise", "percentage": 85, "explanation": "Premium hand, raise for value"},
                        {"action": "Call", "percentage": 15, "explanation": "Can call if there's already action"}
                    ],
                    "confidence": 0.9,
                    "explanation": "Premium hands should usually raise from blinds",
                    "range_notes": "Top 15% of hands for blinds"
                }
            else:
                return {
                    "actions": [
                        {"action": "Call", "percentage": 70, "explanation": "Blinds allow for wider calling ranges"},
                        {"action": "Raise", "percentage": 20, "explanation": "Can raise as a bluff or for value"},
                        {"action": "Fold", "percentage": 10, "explanation": "Can fold very weak hands"}
                    ],
                    "confidence": 0.75,
                    "explanation": "Blinds allow for wider ranges due to pot odds",
                    "range_notes": "Top 60% of hands for blinds"
                }
        
        return {
            "actions": [{"action": "Error", "percentage": 100, "explanation": "Invalid position"}],
            "confidence": 0,
            "explanation": "Invalid position",
            "range_notes": "Please select a valid position"
        }
    
    def get_postflop_advice(self, hole_cards, community_cards, position, action, stack_size, pot_size, game_stage):
        """Get postflop GTO advice"""
        
        # Simple postflop evaluation
        hand_strength = self.evaluate_postflop_strength(hole_cards, community_cards)
        
        if hand_strength == 'nuts':
            return {
                "actions": [
                    {"action": "Bet", "percentage": 80, "explanation": "Nuts, bet for value"},
                    {"action": "Check", "percentage": 20, "explanation": "Can check to trap"}
                ],
                "confidence": 0.9,
                "explanation": "Nuts should usually bet for value",
                "range_notes": "Strongest possible hand"
            }
        elif hand_strength == 'strong':
            return {
                "actions": [
                    {"action": "Bet", "percentage": 70, "explanation": "Strong hand, bet for value"},
                    {"action": "Check", "percentage": 30, "explanation": "Can check for pot control"}
                ],
                "confidence": 0.8,
                "explanation": "Strong hands should usually bet for value",
                "range_notes": "Strong made hand or draw"
            }
        elif hand_strength == 'medium':
            return {
                "actions": [
                    {"action": "Check", "percentage": 60, "explanation": "Medium hand, check for pot control"},
                    {"action": "Bet", "percentage": 40, "explanation": "Can bet for value or as bluff"}
                ],
                "confidence": 0.7,
                "explanation": "Medium hands can check or bet depending on situation",
                "range_notes": "Medium strength hand"
            }
        else:
            return {
                "actions": [
                    {"action": "Check", "percentage": 80, "explanation": "Weak hand, check to avoid losing more"},
                    {"action": "Bet", "percentage": 20, "explanation": "Can bet as a bluff"}
                ],
                "confidence": 0.75,
                "explanation": "Weak hands should usually check",
                "range_notes": "Weak hand or draw"
            }
    
    def evaluate_hand_strength(self, hole_cards):
        """Simple hand strength evaluation for preflop"""
        # This is a simplified evaluation - in practice you'd want a more sophisticated system
        premium_hands = ['AA', 'KK', 'QQ', 'JJ', 'AKs', 'AKo']
        strong_hands = ['TT', '99', 'AQs', 'AQo', 'AJs', 'KQs']
        
        # Sort cards for consistent evaluation
        card1, card2 = sorted(hole_cards, reverse=True)
        hand = f"{card1[0]}{card2[0]}"
        
        if card1[1] == card2[1]:  # Suited
            hand += 's'
        else:
            hand += 'o'
        
        if hand in premium_hands:
            return 'premium'
        elif hand in strong_hands:
            return 'strong'
        else:
            return 'weak'
    
    def evaluate_postflop_strength(self, hole_cards, community_cards):
        """Simple postflop hand strength evaluation"""
        # This is a placeholder - in practice you'd want a proper hand evaluator
        total_cards = len(community_cards) + 2
        
        if total_cards >= 5:  # River
            return 'medium'  # Placeholder
        elif total_cards >= 4:  # Turn
            return 'medium'  # Placeholder
        else:  # Flop
            return 'medium'  # Placeholder
    
    def handle_quiz(self):
        # Generate a quiz question
        quiz_question = {
            "question": "You're on the button with A♠ K♠. UTG raises 3x. What's the GTO play?",
            "options": ["Fold", "Call", "3-bet", "All-in"],
            "correct_answer": 2,
            "explanation": "AKs is a premium hand that should 3-bet for value and to isolate the raiser."
        }
        
        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        
        self.wfile.write(json.dumps(quiz_question).encode())
    
    def handle_session(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data.decode('utf-8'))
        
        # Save session data to Supabase
        try:
            result = supabase.table('sessions').insert(data).execute()
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            
            response = {"status": "saved", "data": result.data}
            self.wfile.write(json.dumps(response).encode())
        except Exception as e:
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            
            response = {"error": str(e)}
            self.wfile.write(json.dumps(response).encode())

def analyze_situation(game_stage, hole_cards, community_cards, position, action_sequence, stack_size, pot_size):
    """Analyze the poker situation and provide GTO advice"""
    
    # Calculate hand strength (simplified)
    hand_strength = calculate_hand_strength(hole_cards, community_cards, game_stage)
    
    # Analyze action sequence
    last_action = action_sequence[-1] if action_sequence else None
    action_count = len(action_sequence)
    
    # Determine pot odds and position strength
    pot_odds = calculate_pot_odds(action_sequence, pot_size, stack_size)
    position_strength = get_position_strength(position)
    
    if game_stage == 'preflop':
        return analyze_preflop_situation(
            hole_cards, position, action_sequence, 
            hand_strength, pot_odds, position_strength, stack_size
        )
    else:
        return analyze_postflop_situation(
            hole_cards, community_cards, position, action_sequence,
            hand_strength, pot_odds, position_strength, stack_size, pot_size, game_stage
        )

def calculate_hand_strength(hole_cards, community_cards, game_stage):
    """Calculate hand strength (0-1 scale)"""
    # Simplified hand strength calculation
    ranks = ['2', '3', '4', '5', '6', '7', '8', '9', 'T', 'J', 'Q', 'K', 'A']
    
    # Get hole card ranks
    hole_ranks = [card[0] for card in hole_cards]
    hole_rank_values = [ranks.index(rank) for rank in hole_ranks]
    
    # Check for pairs, suited, connected
    is_pair = hole_ranks[0] == hole_ranks[1]
    is_suited = hole_cards[0][1] == hole_cards[1][1]
    is_connected = abs(hole_rank_values[0] - hole_rank_values[1]) <= 2
    is_broadway = all(rank in ['T', 'J', 'Q', 'K', 'A'] for rank in hole_ranks)
    
    # Base strength
    strength = 0.3
    
    # Adjust for hand characteristics
    if is_pair:
        strength += 0.3
        if hole_ranks[0] in ['A', 'K', 'Q', 'J']:
            strength += 0.2
    elif is_broadway:
        strength += 0.2
        if is_suited:
            strength += 0.1
        if is_connected:
            strength += 0.1
    elif is_suited:
        strength += 0.1
    elif is_connected:
        strength += 0.05
    
    # Postflop adjustments
    if game_stage != 'preflop' and community_cards:
        # Simplified postflop strength (in real implementation, would evaluate actual hand)
        strength += 0.1 if len(community_cards) >= 3 else 0
    
    return min(strength, 1.0)

def calculate_pot_odds(action_sequence, pot_size, stack_size):
    """Calculate pot odds based on action sequence"""
    if not action_sequence:
        return 1.0
    
    last_action = action_sequence[-1]
    if last_action.get('betSize'):
        call_amount = last_action['betSize']
        pot_odds = pot_size / call_amount if call_amount > 0 else 1.0
        return min(pot_odds, 10.0)  # Cap at 10:1
    
    return 1.0

def get_position_strength(position):
    """Get position strength (0-1 scale)"""
    position_strengths = {
        'UTG': 0.2, 'UTG+1': 0.3, 'MP': 0.4, 'MP+1': 0.5,
        'CO': 0.7, 'BTN': 0.9, 'SB': 0.8, 'BB': 0.6
    }
    return position_strengths.get(position, 0.5)

def analyze_preflop_situation(hole_cards, position, action_sequence, hand_strength, pot_odds, position_strength, stack_size):
    """Analyze preflop situation and provide GTO advice"""
    
    last_action = action_sequence[-1] if action_sequence else None
    action_count = len(action_sequence)
    
    # Determine the situation type
    if action_count == 0:
        # First to act
        return get_first_action_advice(hole_cards, position, hand_strength, position_strength, stack_size)
    elif last_action and last_action['action'] in ['Raise', '3-bet', '4-bet']:
        # Facing a raise
        return get_facing_raise_advice(hole_cards, position, last_action, hand_strength, pot_odds, position_strength, stack_size)
    elif last_action and last_action['action'] == 'Call':
        # Facing a call
        return get_facing_call_advice(hole_cards, position, last_action, hand_strength, pot_odds, position_strength, stack_size)
    else:
        # Other situations
        return get_general_advice(hole_cards, position, action_sequence, hand_strength, pot_odds, position_strength, stack_size)

def get_first_action_advice(hole_cards, position, hand_strength, position_strength, stack_size):
    """Advice for first to act"""
    
    # Strong hands
    if hand_strength > 0.8:
        return {
            'actions': [
                {'action': 'Raise 2.5BB', 'percentage': 80, 'explanation': 'Strong hand, standard raise for value'},
                {'action': 'Raise 3BB', 'percentage': 15, 'explanation': 'Premium hand, larger raise for more value'},
                {'action': 'Raise 4BB', 'percentage': 5, 'explanation': 'Very strong hand, aggressive sizing'}
            ],
            'confidence': 0.9,
            'explanation': 'Premium hand, raise for value',
            'range_notes': 'This hand is in the top 5% of hands for this position'
        }
    
    # Medium-strong hands
    elif hand_strength > 0.6:
        if position_strength > 0.6:
            return {
                'actions': [
                    {'action': 'Raise 2.5BB', 'percentage': 70, 'explanation': 'Good hand in good position, raise for value'},
                    {'action': 'Raise 3BB', 'percentage': 20, 'explanation': 'Strong hand, larger raise'},
                    {'action': 'Fold', 'percentage': 10, 'explanation': 'Sometimes fold in early position'}
                ],
                'confidence': 0.8,
                'explanation': 'Good hand in position, raise for value',
                'range_notes': 'This hand is in the top 15% of hands for this position'
            }
        else:
            return {
                'actions': [
                    {'action': 'Fold', 'percentage': 60, 'explanation': 'Medium hand in early position, fold'},
                    {'action': 'Raise 2.5BB', 'percentage': 30, 'explanation': 'Decent hand, sometimes raise'},
                    {'action': 'Raise 3BB', 'percentage': 10, 'explanation': 'Strong hand, larger raise'}
                ],
                'confidence': 0.7,
                'explanation': 'Medium hand in early position, mostly fold',
                'range_notes': 'This hand is in the top 25% of hands for this position'
            }
    
    # Medium hands
    elif hand_strength > 0.4:
        if position_strength > 0.7:
            return {
                'actions': [
                    {'action': 'Raise 2.5BB', 'percentage': 50, 'explanation': 'Decent hand in good position'},
                    {'action': 'Fold', 'percentage': 40, 'explanation': 'Sometimes fold medium hands'},
                    {'action': 'Raise 3BB', 'percentage': 10, 'explanation': 'Occasionally larger raise'}
                ],
                'confidence': 0.6,
                'explanation': 'Medium hand in position, mix of raise and fold',
                'range_notes': 'This hand is in the top 35% of hands for this position'
            }
        else:
            return {
                'actions': [
                    {'action': 'Fold', 'percentage': 80, 'explanation': 'Medium hand in early position, fold'},
                    {'action': 'Raise 2.5BB', 'percentage': 20, 'explanation': 'Sometimes raise for balance'}
                ],
                'confidence': 0.7,
                'explanation': 'Medium hand in early position, mostly fold',
                'range_notes': 'This hand is in the top 40% of hands for this position'
            }
    
    # Weak hands
    else:
        if position_strength > 0.8:
            return {
                'actions': [
                    {'action': 'Fold', 'percentage': 70, 'explanation': 'Weak hand, mostly fold'},
                    {'action': 'Raise 2.5BB', 'percentage': 30, 'explanation': 'Sometimes raise for balance in position'}
                ],
                'confidence': 0.6,
                'explanation': 'Weak hand in position, mostly fold',
                'range_notes': 'This hand is in the top 50% of hands for this position'
            }
        else:
            return {
                'actions': [
                    {'action': 'Fold', 'percentage': 95, 'explanation': 'Weak hand in early position, fold'},
                    {'action': 'Raise 2.5BB', 'percentage': 5, 'explanation': 'Rarely raise for balance'}
                ],
                'confidence': 0.9,
                'explanation': 'Weak hand in early position, fold',
                'range_notes': 'This hand is in the bottom 50% of hands for this position'
            }

def get_facing_raise_advice(hole_cards, position, last_action, hand_strength, pot_odds, position_strength, stack_size):
    """Advice when facing a raise"""
    
    raise_size = last_action.get('betSize', 2.5)
    is_3bet = last_action['action'] == '3-bet'
    is_4bet = last_action['action'] == '4-bet'
    
    # Very strong hands
    if hand_strength > 0.85:
        if is_4bet:
            return {
                'actions': [
                    {'action': 'All-in', 'percentage': 80, 'explanation': 'Very strong hand, get it in'},
                    {'action': '4-bet 25BB', 'percentage': 20, 'explanation': 'Sometimes smaller 4-bet'}
                ],
                'confidence': 0.9,
                'explanation': 'Very strong hand facing 4-bet, get it in',
                'range_notes': 'This hand is in the top 2% of hands for this situation'
            }
        elif is_3bet:
            return {
                'actions': [
                    {'action': '4-bet 25BB', 'percentage': 70, 'explanation': 'Strong hand, 4-bet for value'},
                    {'action': 'Call', 'percentage': 20, 'explanation': 'Sometimes call for deception'},
                    {'action': 'All-in', 'percentage': 10, 'explanation': 'Very strong hand, sometimes all-in'}
                ],
                'confidence': 0.8,
                'explanation': 'Strong hand facing 3-bet, mostly 4-bet',
                'range_notes': 'This hand is in the top 5% of hands for this situation'
            }
        else:
            return {
                'actions': [
                    {'action': '3-bet 8BB', 'percentage': 70, 'explanation': 'Strong hand, 3-bet for value'},
                    {'action': 'Call', 'percentage': 25, 'explanation': 'Sometimes call for deception'},
                    {'action': 'Fold', 'percentage': 5, 'explanation': 'Rarely fold strong hands'}
                ],
                'confidence': 0.8,
                'explanation': 'Strong hand facing raise, mostly 3-bet',
                'range_notes': 'This hand is in the top 10% of hands for this situation'
            }
    
    # Strong hands
    elif hand_strength > 0.7:
        if is_3bet or is_4bet:
            return {
                'actions': [
                    {'action': 'Call', 'percentage': 60, 'explanation': 'Strong hand, call for value'},
                    {'action': 'Fold', 'percentage': 30, 'explanation': 'Sometimes fold to aggression'},
                    {'action': '4-bet 25BB', 'percentage': 10, 'explanation': 'Occasionally 4-bet for value'}
                ],
                'confidence': 0.7,
                'explanation': 'Strong hand facing aggression, mostly call',
                'range_notes': 'This hand is in the top 15% of hands for this situation'
            }
        else:
            return {
                'actions': [
                    {'action': 'Call', 'percentage': 50, 'explanation': 'Strong hand, call for value'},
                    {'action': '3-bet 8BB', 'percentage': 40, 'explanation': 'Sometimes 3-bet for value'},
                    {'action': 'Fold', 'percentage': 10, 'explanation': 'Rarely fold strong hands'}
                ],
                'confidence': 0.7,
                'explanation': 'Strong hand facing raise, mix of call and 3-bet',
                'range_notes': 'This hand is in the top 20% of hands for this situation'
            }
    
    # Medium hands
    elif hand_strength > 0.5:
        if pot_odds > 3.0 and position_strength > 0.6:
            return {
                'actions': [
                    {'action': 'Call', 'percentage': 60, 'explanation': 'Good pot odds, call for value'},
                    {'action': 'Fold', 'percentage': 40, 'explanation': 'Sometimes fold medium hands'}
                ],
                'confidence': 0.6,
                'explanation': 'Medium hand with good pot odds, mostly call',
                'range_notes': 'This hand is in the top 30% of hands for this situation'
            }
        else:
            return {
                'actions': [
                    {'action': 'Fold', 'percentage': 70, 'explanation': 'Medium hand, fold to aggression'},
                    {'action': 'Call', 'percentage': 30, 'explanation': 'Sometimes call with good odds'}
                ],
                'confidence': 0.7,
                'explanation': 'Medium hand facing aggression, mostly fold',
                'range_notes': 'This hand is in the top 40% of hands for this situation'
            }
    
    # Weak hands
    else:
        return {
            'actions': [
                {'action': 'Fold', 'percentage': 90, 'explanation': 'Weak hand, fold to aggression'},
                {'action': 'Call', 'percentage': 10, 'explanation': 'Rarely call with very good odds'}
            ],
            'confidence': 0.8,
            'explanation': 'Weak hand facing aggression, fold',
            'range_notes': 'This hand is in the bottom 50% of hands for this situation'
        }

def get_facing_call_advice(hole_cards, position, last_action, hand_strength, pot_odds, position_strength, stack_size):
    """Advice when facing a call"""
    return {
        'actions': [
            {'action': 'Raise 3BB', 'percentage': 60, 'explanation': 'Good hand, raise for value'},
            {'action': 'Call', 'percentage': 30, 'explanation': 'Sometimes call for pot control'},
            {'action': 'Fold', 'percentage': 10, 'explanation': 'Rarely fold good hands'}
        ],
        'confidence': 0.7,
        'explanation': 'Facing a call, raise for value',
        'range_notes': 'This hand is in the top 25% of hands for this situation'
    }

def get_general_advice(hole_cards, position, action_sequence, hand_strength, pot_odds, position_strength, stack_size):
    """General advice for other situations"""
    return {
        'actions': [
            {'action': 'Call', 'percentage': 50, 'explanation': 'Decent hand, call for value'},
            {'action': 'Fold', 'percentage': 30, 'explanation': 'Sometimes fold to aggression'},
            {'action': 'Raise 2.5BB', 'percentage': 20, 'explanation': 'Occasionally raise for value'}
        ],
        'confidence': 0.6,
        'explanation': 'Mixed strategy based on situation',
        'range_notes': 'This hand is in the top 35% of hands for this situation'
    }

def analyze_postflop_situation(hole_cards, community_cards, position, action_sequence, hand_strength, pot_odds, position_strength, stack_size, pot_size, game_stage):
    """Analyze postflop situation and provide GTO advice"""
    
    # Simplified postflop analysis
    if not action_sequence:
        # First to act
        if hand_strength > 0.7:
            return {
                'actions': [
                    {'action': 'Bet 0.75BB', 'percentage': 70, 'explanation': 'Strong hand, bet for value'},
                    {'action': 'Bet 1BB', 'percentage': 20, 'explanation': 'Very strong hand, larger bet'},
                    {'action': 'Check', 'percentage': 10, 'explanation': 'Sometimes check for deception'}
                ],
                'confidence': 0.8,
                'explanation': 'Strong hand, bet for value',
                'range_notes': 'This hand is in the top 20% of hands for this situation'
            }
        elif hand_strength > 0.5:
            return {
                'actions': [
                    {'action': 'Check', 'percentage': 60, 'explanation': 'Medium hand, check for pot control'},
                    {'action': 'Bet 0.5BB', 'percentage': 40, 'explanation': 'Sometimes bet for value'}
                ],
                'confidence': 0.6,
                'explanation': 'Medium hand, mostly check',
                'range_notes': 'This hand is in the top 40% of hands for this situation'
            }
        else:
            return {
                'actions': [
                    {'action': 'Check', 'percentage': 90, 'explanation': 'Weak hand, check'},
                    {'action': 'Bet 0.5BB', 'percentage': 10, 'explanation': 'Rarely bet for balance'}
                ],
                'confidence': 0.8,
                'explanation': 'Weak hand, check',
                'range_notes': 'This hand is in the bottom 50% of hands for this situation'
            }
    else:
        # Facing action
        last_action = action_sequence[-1]
        if last_action['action'] in ['Bet', 'Raise']:
            if hand_strength > 0.8:
                return {
                    'actions': [
                        {'action': 'Raise 2.5BB', 'percentage': 70, 'explanation': 'Very strong hand, raise for value'},
                        {'action': 'Call', 'percentage': 30, 'explanation': 'Sometimes call for deception'}
                    ],
                    'confidence': 0.8,
                    'explanation': 'Very strong hand facing bet, raise for value',
                    'range_notes': 'This hand is in the top 10% of hands for this situation'
                }
            elif hand_strength > 0.6:
                return {
                    'actions': [
                        {'action': 'Call', 'percentage': 60, 'explanation': 'Strong hand, call for value'},
                        {'action': 'Fold', 'percentage': 40, 'explanation': 'Sometimes fold to aggression'}
                    ],
                    'confidence': 0.7,
                    'explanation': 'Strong hand facing bet, mostly call',
                    'range_notes': 'This hand is in the top 25% of hands for this situation'
                }
            else:
                return {
                    'actions': [
                        {'action': 'Fold', 'percentage': 80, 'explanation': 'Weak hand, fold to aggression'},
                        {'action': 'Call', 'percentage': 20, 'explanation': 'Sometimes call with good odds'}
                    ],
                    'confidence': 0.7,
                    'explanation': 'Weak hand facing bet, mostly fold',
                    'range_notes': 'This hand is in the bottom 50% of hands for this situation'
                }
        else:
            return {
                'actions': [
                    {'action': 'Call', 'percentage': 50, 'explanation': 'Decent hand, call for value'},
                    {'action': 'Fold', 'percentage': 30, 'explanation': 'Sometimes fold to aggression'},
                    {'action': 'Raise 2.5BB', 'percentage': 20, 'explanation': 'Occasionally raise for value'}
                ],
                'confidence': 0.6,
                'explanation': 'Mixed strategy based on situation',
                'range_notes': 'This hand is in the top 35% of hands for this situation'
            }

if __name__ == '__main__':
    app.run(debug=True) 