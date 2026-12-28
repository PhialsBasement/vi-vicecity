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
    # Cortez' missions: his waiter with the lobster, and a second guard
    "cs_servrb": ("s_m_x_aa_waitingstaffformal_00", "outfit_01"), "cs_cgonb": ("s_m_x_aa_privatesecurityhigh_00", "outfit_03"),
    # The bikers, the Count's works, Diaz, the Cubans, the Haitians, the film studio and Love Fist: our choices, by who they are in the original
    "csbigm": ("g_m_m_finalchapter_ldr_00", "outfit_01"), "cs_mgoona": ("g_m_m_finalchapter_00", "outfit_02"), "cs_mserver": ("s_f_x_aa_bartenderdive_00", "outfit_01"),
    "cskelly": ("a_m_o_aa_genpopretireecasual_mixed_mixed_mid_00", "outfit_01"), "cs_dgoonc": ("g_m_m_coa_cartel_00", "outfit_04"),
    "cs_floozya": ("a_f_y_aa_nightlife_sexy_mixed_mid_00", "outfit_01"), "cs_floozyc": ("a_f_y_aa_nightlife_sexy_mixed_mid_00", "outfit_05"),
    "cspapa": ("a_m_o_aa_genpopcuban_mixed_mixed_mid_00", "outfit_01"), "csumbto": ("a_m_x_aa_genpopcuban_casual_mixed_mid_00", "outfit_04"),
    "csumbtowet": ("a_m_x_aa_genpopcuban_casual_mixed_mid_00", "outfit_04"), "cspepe": ("a_m_y_aa_genpopcuban_casual_mixed_mid_00", "outfit_01"),
    "cspablo": ("a_m_y_aa_genpopcuban_casual_mixed_mid_00", "outfit_02"), "csapoulet": ("cs_swamp_witch", "outfit_00"),
    "csjuggz": ("a_f_y_aa_nightlife_sexy_mixed_mid_00", "outfit_08"), "cs_cmraman": ("s_m_x_aa_photographer_00", "outfit_01"),
    "cs_mporna": ("a_m_y_aa_nightlife_sexy_mixed_mid_00", "outfit_01"), "csdick": ("s_m_x_kl_musicianrock_00", "outfit_02"), "cspercy": ("s_m_x_kl_musicianrock_00", "outfit_03"),
    "cscamj": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_04"), "psycho": ("a_m_x_aa_altfashion_nightlife_mixed_high_00", "outfit_01"),
    # Those who sell the businesses: Maude of the ice cream factory, Doris and two drivers of the taxi firm, Dwaine and Jethro of the boatyard. Our choices too
    "csmaude": ("a_f_o_aa_genpopretireecasual_mixed_mixed_mid_00", "outfit_01"), "csdoris": ("a_f_o_aa_genpopruralretiree_mixed_mixed_mid_00", "outfit_01"),
    "cs_cdrivra": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_05"), "cs_cdrivrb": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_06"),
    "csdwayn": ("a_m_x_ca_boatowner_casual_mixed_mid_00", "outfit_01"), "csjetro": ("a_m_x_ca_boatowner_casual_mixed_mid_00", "outfit_02"),
    # Phil is GTA VI's own, the owner's choice. The rest are ours: Mercedes in another dress, Hilary the driver, two at the shooting range, two bikers, the film crew, Sonny's men at the end
    "csphil": ("cs_phil_cassidy", "outfit_01"), "csmerc": ("cs_bianca_celestino", "outfit_00"), "cshlary": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_12"),
    "cs_shootra": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_14"), "cs_shootrb": ("s_m_x_aa_cattlerancher_00", "outfit_04"),
    "cs_bka": ("g_m_m_finalchapter_00", "outfit_05"), "cs_bkb": ("g_m_m_finalchapter_00", "outfit_06"),
    "cs_crewa": ("s_m_x_aa_photographer_00", "outfit_03"), "cs_crewb": ("s_m_x_aa_photographer_00", "outfit_05"),
    "m_y_gjam_lo_01": ("g_m_m_fap_02", "outfit_03"),       # a Haitian in his factory as it blows up
    "cs_printra": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_16"), "cs_printrb": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_17"),
    "cs_printrc": ("a_m_x_aa_trailerpark_mixed_mixed_low_00", "outfit_18"),          # of the print works
    "cs_findead1": ("g_m_m_italian_mafia_00", "outfit_10"), "cs_findead2": ("g_m_m_italian_mafia_00", "outfit_12"), "cs_findead3": ("g_m_m_italian_mafia_00", "outfit_14"),
    # Back Alley Brawl. Lance is the owner's choice; the three cooks share a model, so each has his own by his name in the scene
    "csbuddy": ("cs_jerry_turner", 0xF7C6ED90), "cs_bounca": ("s_m_m_aa_bouncerhigh_00", "outfit_11"), "cs_floozyb": ("a_f_y_aa_nightlife_sexy_mixed_mid_00", "outfit_12"),
    "cs_chef1": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_01"), "cs_chef2": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_04"), "cs_chef3": ("s_m_x_aa_kitchenstaffcasual_00", "outfit_07")}
CHANGED = ("csumbto",)                            # who has two models in one scene, before and after he gets wet: one of them is above or below the room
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


BY_SCRIPT = ("cstommy", "cstommy2", "somebody", "chef")      # roles that the scripts put people in


def is_missing(actor):
    """Somebody whom nobody plays: he would not be seen"""
    return model(actor) is None and actor["name"].split("-")[0] not in BY_SCRIPT
