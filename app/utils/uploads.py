# In app/utils/uploads.py

import os
import secrets
from PIL import Image
from flask import current_app

def save_image(form_picture, subfolder, output_size=(800, 800)):
    """
    Saves and resizes an uploaded image (profile or product) with high quality.
    
    Args:
        form_picture: The uploaded file object from the form.
        subfolder (str): The subfolder within 'static/images' (e.g., 'profile_pics', 'product_images').
        output_size (tuple): The maximum dimensions (width, height) for the resized image.
        
    Returns:
        The generated filename (e.g., 'randomhex.jpg').
    """
    # 1. Generate a random, secure filename
    random_hex = secrets.token_hex(12) # Increased hex length for more uniqueness
    _, f_ext = os.path.splitext(form_picture.filename)
    picture_fn = random_hex + f_ext
    
    # 2. Construct the full save path using the provided subfolder
    picture_path = os.path.join(current_app.root_path, 'static/images', subfolder, picture_fn)
    
    # 3. Ensure the target directory exists
    output_dir = os.path.dirname(picture_path)
    os.makedirs(output_dir, exist_ok=True)

    # 4. High-quality resizing logic
    i = Image.open(form_picture)

    # Convert images with transparency (like PNG) to RGB to ensure compatibility with JPEG
    if i.mode in ("RGBA", "P"):
        i = i.convert("RGB")
        
    # Use thumbnail to resize while maintaining aspect ratio
    i.thumbnail(output_size)
    
    # 5. Save with optimized quality settings
    if f_ext.lower() in ['.jpg', '.jpeg']:
        i.save(picture_path, quality=90) # 90 is a great balance of quality and file size
    else:
        # For PNGs or other formats, just save
        i.save(picture_path, optimize=True)
    
    return picture_fn