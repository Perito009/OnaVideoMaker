
import json
import os
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path
import requests
from faster_whisper import WhisperModel
from openai import OpenAI

#        process_vod(video, chat_file)
