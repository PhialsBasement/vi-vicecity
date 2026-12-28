"""Who of GTA VI plays somebody of GTA IV's who has no part in cast.py: by what GTA IV's name of the model says, always the same person for the same model in the same mission.
The owner's own choices go into cast.py or into a mission's description, and come before these."""
import re

MAN, WOMAN = "a_m_x_aa_vicecityphony_sports_mixed_mid_00", "a_f_x_aa_genpoppoorrural_mixed_mixed_low_00"
# What is in the name, and who it is then; the first that fits. Each gang of GTA IV's has one of GTA VI's to itself: in GTA VI a model belongs to its gang, and all who are
# in it turn on whoever shoots one of them, whatever side a script has put them on. So only enemies of the player are of a gang; the others are who NO_GANG has for it.
POLICE = "s_m_x_vb_policeambient_00"
KINDS = ((r"^m_[my]_(cop|strooper)", POLICE), (r"^f_.*hooker", "a_f_y_aa_nightlife_sexy_mixed_mid_00"), (r"^f_.*(gymgal|street|cool)", "a_f_x_aa_activewear_casual_mixed_mid_00"), (r"^f_.*(business|rich|socialite|manhat|villbo)", "a_f_x_aa_daywearelegant_mixed_mixed_high_00"),
         (r"^f_.*(ff_|waitress|shop)", "s_f_y_aa_waitingstaffformal_00"), (r"^f_", WOMAN),
         (r"cook|shortorder|ff_|streetfood", "s_m_x_aa_kitchenstaffcasual_00"), (r"securityman|armoured|enforcer|helipilot", "s_m_x_aa_privatesecurityhigh_00"),
         (r"fbi|swat|noose", "s_m_x_privatesecuritybodyguard_00"), (r"bouncer|goon|hardman", "s_m_m_aa_bouncerhigh_00"),
         (r"business|lawyer|rich|suited|gtri_hi|gru2_hi", "a_m_m_aa_corporate_formal_mixed_high_00"), (r"gmaf|mob|vinny|dmitri|ig_darko|ig_derrick", "g_m_m_italian_mafia_00"), (r"french_tom", "s_m_x_aa_privatesecurityhigh_00"),
         (r"glat|latin", "a_m_x_aa_genpopcuban_casual_mixed_mid_00"), (r"dealer|drug", "g_m_m_coa_cartel_00"), (r"gjam|gafr", "g_m_m_fap_02"),
         (r"gbik|gun_?nut", "g_m_m_finalchapter_00"), (r"gru|galb|giri|darko", "g_m_m_koltandassoc_00"),
         (r"sweeper|tuna|factory|pindus|construct|garbage|mechanic|trucker|postal|janitor|chopshop", "a_m_x_aa_trailerpark_mixed_mixed_low_00"),
         (r"crack|bum|tramp|alcoholic|loony", "a_m_x_aa_vagrant_mixed_mixed_low_00"), (r"gym|runner|tennis|skate", "a_m_x_aa_activewear_sport_mixed_mid_00"))
NO_GANG = {"g_m_m_italian_mafia_00": "s_m_m_aa_bouncerhigh_00", "g_m_m_coa_cartel_00": "a_m_x_aa_genpopcuban_casual_mixed_mid_00", "g_m_m_fap_02": MAN,
           "g_m_m_finalchapter_00": "a_m_x_aa_trailerpark_mixed_mixed_low_00", "g_m_m_koltandassoc_00": "s_m_x_aa_privatesecurityhigh_00"}
# Characters of the story, who are in cutscenes too: the slot of GTA IV's that they stand in, and who they are in cast.py
CHARACTERS = {"ig_anthony": "csgonz", "ig_bledar": "csdiaz", "ig_liljacob": "csbuddy", "ig_liljacobw": "csbuddy", "ig_sarah": "cscandy", "ig_anna": "csmerc2",
              "ig_ricky": "csjezz", "ig_jeff": "csdick", "ig_kenny": "cspercy", "ig_dardan": "cscamj", "ig_bernie_crane": "psycho",
              "ig_brucie": "csphil", "ig_bulgarin": "cshlary", "ig_faustin": "cscolo", "ig_vlad": "cssonny"}
LOOKS = 9                                         # outfit_01 to outfit_09, which all of these have


def lookalike(name, number, nth=0, is_enemy=False):
    """(model, look) for a model's name in peds.ide, or None as the name, and its number; nth: of several with this model, each has another look; is_enemy: all of them hate the player"""
    name = (name or "").lower()
    kind = next((model for words, model in KINDS if re.search(words, name)), MAN)
    if not is_enemy:
        kind = NO_GANG.get(kind, kind)
    return kind, "outfit_%02d" % ((number + nth) % LOOKS + 1)
