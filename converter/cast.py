"""Who plays whom: for each of the original's people a model of GTA VI, and which of its looks.

A model has a list of looks, each a whole person with face, hair and clothes (packs.rpf, kitped_definitions). Without one named the game picks another every time.
Nearly all are called outfit_01 and so on; the names of the others are only known by their joaat. To change somebody's look, change the name here: test_scene_pack.py checks that
the model has it. Characters of GTA VI's own story have the one that the game itself gives them, but for Ken's.
"""
from rpf9_rename import joaat

CAST = {
    # The introduction
    "cssonny": ("cs_giorgio_gallo", "outfit_00"), "cs_sfrenda": ("a_m_m_aa_corporate_formal_mixed_high_00", "outfit_01"), "cs_sfrendb": ("g_m_m_italian_mafia_02", "outfit_01"),
    "cs_sgoona": ("g_m_m_italian_mafia_00", "outfit_01"), "cs_sgoonb": ("g_m_m_italian_mafia_01", "outfit_01"),
    "csken": ("cs_abe_gonzales", 0x7698AB05),         # as in the scenes of his office; his usual one is for a building site, with a helmet
    "csassa": ("s_m_x_privatesecuritybodyguard_00", "outfit_01"), "csassb": ("s_m_x_aa_privatesecurityhigh_00", "outfit_01"), "csassc": ("s_m_m_aa_bouncerhigh_00", "outfit_01"),
    "csdeal": ("cs_senators_assistant", 0x1E1D1AA1),
    # The Colonel's party. Mercedes is somebody with one look, as she also rides with the player; Kent Paul (here in a Cuban shirt) and Diaz are in GTA VI themselves
    "cscolo": ("a_m_o_aa_sugardaddy_mixed_mixed_high_00", "outfit_01"), "csmerc2": ("cs_bianca_celestino", "outfit_00"), "cskent": ("cs_kent_paul", 0xCEF81632),
    "cscandy": ("a_f_y_aa_sugarbaby_swim_mixed_high_00", "outfit_01"), "csalsb2": ("a_m_x_aa_daywearelegant_mixed_mixed_high_00", "outfit_01"),
    "csavery": ("s_m_x_aa_cattlerancher_00", "outfit_01"), "csbj": ("a_m_m_aa_bigshot_nightlife_mixed_high_00", "outfit_01"),
    "csjezz": ("s_m_x_kl_musicianrock_00", "outfit_01"), "csgonz": ("a_m_x_aa_genpopcuban_casual_mixed_mid_00", "outfit_01"),
    "csrich": ("a_m_x_aa_daywearcountryclubelegant_mixed_mixed_high_00", "outfit_01"), "csdirec": ("a_m_m_aa_bigshot_beachpop_mixed_high_00", "outfit_01"),
    "csdlove": ("a_m_m_aa_corporate_formal_mixed_high_00", "outfit_03"),
    "csdiaz": ("cs_ricardo_diaz", "outfit_01"), "cs_dgoona": ("g_m_m_coa_cartel_00", "outfit_02"), "cs_dgoonb": ("g_m_m_coa_cartel_00", "outfit_03"),
    "cs_cgona": ("s_m_x_aa_privatesecurityhigh_00", "outfit_02"), "cs_servra": ("s_f_y_aa_waitingstaffformal_00", "outfit_02"),
    "cs_wfyg1": ("a_f_x_aa_daywearelegant_mixed_mixed_high_00", "outfit_01"), "cs_wfyg2": ("a_f_x_aa_yachtwear_mixed_mixed_mid_00", "outfit_01"),
    # Back Alley Brawl. Lance is the owner's choice; the three cooks share a model, so each has his own by his name in the scene
    "csbuddy": ("cs_jerry_turner", 0xF7C6ED90), "cs_bounca": ("s_m_m_aa_bouncerhigh_00", "outfit_11"), "cs_floozyb": ("a_f_y_aa_nightlife_sexy_mixed_mid_00", "outfit_12"),
    "cs_chef1": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_01"), "cs_chef2": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_04"), "cs_chef3": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_07")}
NOBODY = (None, 0)                                # the script puts the player there


def part(actor):
    """Who plays an actor of a scene, by his own name there, else by his model"""
    return CAST.get(actor["name"].split("-")[0]) or CAST.get(actor["model"], NOBODY)


def model(actor):
    return part(actor)[0]


def look(actor):
    """joaat of its name"""
    name = part(actor)[1]
    return joaat(name) if isinstance(name, str) else name
