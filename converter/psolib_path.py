"""OpenVI's library for the game's data files, which lies in a folder of its own beside its modules."""
import os
import sys

import rpf9_write

sys.path.append(os.path.join(os.path.dirname(rpf9_write.__file__), "psolib"))
from pres_decode import ParsedResource  # noqa: E402, F401
from pso_decode import Pso  # noqa: E402, F401
from pso_write import append_strings_to_array, fix_checksum  # noqa: E402, F401
