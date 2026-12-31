from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
from werkzeug.datastructures import FileStorage
import app as api


class PhotoUploadGeometryTests(unittest.TestCase):
    def test_collage_quality_tiers_only_apply_to_supported_uploads(self):
        for count, width, kib in [(2,2400,1024), (3,2400,1024), (4,2800,2048), (6,2800,2048),
                                  (7,3200,3072), (9,3200,3072)]:
            for category in ('issues', 'rectifications'):
                limits = api.photo_upload_limits(f'ywddzx-grid-{count}.jpg', category)
                self.assertEqual((limits[0], limits[2]), (width, kib * 1024))
        for name, category in [('ywddzx-grid-10.jpg', 'issues'), ('other.jpg', 'issues'),
                               ('ywddzx-grid-9.jpg', 'feedback_screenshots')]:
            self.assertEqual(api.photo_upload_limits(name, category), (1600, None, 500 * 1024))

    def test_nine_photo_grid_survives_storage_without_downsizing_or_white_seams(self):
        with tempfile.TemporaryDirectory() as root, patch.multiple(
            api, STORAGE_ROOT=root, ISSUES_STORAGE_DIR=str(Path(root) / 'issues'),
        ):
            image = Image.new('RGB', (3200,2400))
            draw = ImageDraw.Draw(image)
            centers = []
            for index in range(9):
                row, col = divmod(index, 3)
                color = (40 + 60 * col, 60 + 50 * row, 90)
                x, y = round(col * 3200 / 3), row * 800
                draw.rectangle((x,y,round((col+1)*3200/3)-1,y+799), fill=color)
                centers.append(((x+500,y+400),color))
            data = BytesIO()
            image.save(data, format='JPEG', quality=92)
            data.seek(0)
            path = api.save_uploaded_file(FileStorage(data, filename='ywddzx-grid-9.jpg'), 'issues')
            target = Path(root) / path.lstrip('/')
            self.assertLessEqual(target.stat().st_size, 3 * 1024**2)
            with Image.open(target) as saved:
                self.assertEqual(saved.size, image.size)
                for point, color in centers:
                    self.assertLess(max(abs(a-b) for a,b in zip(saved.getpixel(point),color)), 10)
                for low, high in saved.getextrema():
                    self.assertGreater(low, 5)
                    self.assertLess(high, 225)

    def test_issue_and_review_storage_preserve_aspect_and_four_corners(self):
        with tempfile.TemporaryDirectory() as root, patch.multiple(
            api, STORAGE_ROOT=root, ISSUES_STORAGE_DIR=str(Path(root) / 'issues'),
            RECTIFICATIONS_STORAGE_DIR=str(Path(root) / 'rectifications'),
        ), patch('app.get_db_connection', side_effect=AssertionError('No database access in photo test')):
            for category in ('issues', 'rectifications'):
                for width, height in ((2400, 200), (300, 2400), (1200, 800)):
                    with self.subTest(category=category, size=(width, height)):
                        image = Image.new('RGB', (width, height), 'white')
                        draw = ImageDraw.Draw(image)
                        colors = [(255,0,0), (0,255,0), (0,0,255), (255,0,255)]
                        corners = [(0,0), (width*.8,0), (0,height*.8), (width*.8,height*.8)]
                        for color, (x,y) in zip(colors, corners):
                            draw.rectangle((int(x),int(y),int(x+width*.2),int(y+height*.2)), fill=color)
                        data = BytesIO()
                        image.save(data, format='PNG')
                        data.seek(0)
                        relative = api.save_uploaded_file(FileStorage(data, filename='test.png', content_type='image/png'), category)
                        path = Path(root) / relative.lstrip('/')
                        self.assertTrue(path.is_relative_to(root))
                        with Image.open(path) as saved:
                            expected_width = min(1600, width)
                            self.assertEqual(saved.size, (expected_width, max(1,int(height*expected_width/width))))
                            for color, (x,y) in zip(colors, ((.1,.1),(.9,.1),(.1,.9),(.9,.9))):
                                pixel = saved.getpixel((int(saved.width*x),int(saved.height*y)))
                                self.assertTrue(all(abs(a-b)<35 for a,b in zip(pixel,color)), (pixel,color))
