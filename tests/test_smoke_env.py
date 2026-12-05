import shutil


def test_ffmpeg_available():
    assert shutil.which("ffmpeg"), "ffmpeg must be present in the dev/runtime image"
    assert shutil.which("ffprobe")
