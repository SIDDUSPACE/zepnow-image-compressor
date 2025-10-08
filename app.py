from flask import Flask, request, send_file, render_template, flash
from PIL import Image
import io
import traceback  

app = Flask(__name__)
app.secret_key = "secretkey123"

@app.route('/')
def index():
    return render_template('index.html')

def compress_jpeg(img, target_size_kb):
    """
    Compress JPEG using binary search on quality to meet target size.
    Returns compressed buffer and final size.
    """
    min_q, max_q = 10, 95
    best_buffer = None
    best_size = None

    while min_q <= max_q:
        mid_q = (min_q + max_q) // 2
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=mid_q, optimize=True, progressive=True, subsampling='4:2:0')
        size_kb = len(buffer.getvalue()) / 1024

        if size_kb > target_size_kb:
            max_q = mid_q - 1
        else:
            best_buffer = buffer
            best_size = size_kb
            min_q = mid_q + 1

    if best_buffer is None:
        buffer = io.BytesIO()
        img.save(buffer, format='JPEG', quality=10, optimize=True, progressive=True, subsampling='4:2:0')
        best_buffer = buffer
        best_size = len(buffer.getvalue()) / 1024

    return best_buffer, best_size

def compress_png(img, target_size_kb):
    """
    Compress PNG using maximum compression, resize iteratively if needed.
    """
    compress_level = 9
    buffer = io.BytesIO()
    img.save(buffer, format='PNG', optimize=True, compress_level=compress_level)
    size_kb = len(buffer.getvalue()) / 1024

    if size_kb > target_size_kb:
        current_img = img
        total_scale = 1.0
        while size_kb > target_size_kb and total_scale > 0.1:
            new_width = max(1, int(current_img.width * 0.9))
            new_height = max(1, int(current_img.height * 0.9))
            current_img = current_img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            total_scale *= 0.9

            buffer = io.BytesIO()
            current_img.save(buffer, format='PNG', optimize=True, compress_level=compress_level)
            size_kb = len(buffer.getvalue()) / 1024

        img = current_img

    return buffer, size_kb

@app.route('/compress', methods=['POST'])
def compress():
    file = request.files.get('image')
    if not file or file.filename == '':
        flash("Please upload an image!")
        return render_template('index.html')

    try:
        original_data = file.read()
        if len(original_data) == 0:
            raise ValueError("Uploaded file is empty.")
        original_size_kb = len(original_data) / 1024
        print(f"[DEBUG] Original size: {original_size_kb:.1f} KB, filename: {file.filename}")  

        file.seek(0)
        img = Image.open(file)
        print(f"[DEBUG] Image loaded: {img.size}, mode: {img.mode}")  

        output_format = request.form.get('format', 'JPEG').upper()
        target_size_kb = int(request.form.get('size', 100))

        if output_format == 'JPEG' and img.mode in ('RGBA', 'LA'):
            rgb_img = Image.new('RGB', img.size, (255, 255, 255))
            mask = img.split()[-1] if img.mode == 'RGBA' else None
            rgb_img.paste(img, mask=mask)
            img = rgb_img
            print(f"[DEBUG] Converted to RGB for JPEG")  

        if output_format == 'JPEG':
            buffer, final_size = compress_jpeg(img, target_size_kb)
        else:
            buffer, final_size = compress_png(img, target_size_kb)

        reduction = (1 - final_size / original_size_kb) * 100
        flash(f"Original: {original_size_kb:.1f} KB → Compressed: {final_size:.1f} KB ({output_format}, {reduction:.1f}% smaller)")
        print(f"[DEBUG] Compressed to {final_size:.1f} KB ({reduction:.1f}% smaller)")  

        buffer.seek(0)
        if len(buffer.getvalue()) == 0:
            raise ValueError("Compressed buffer is empty.")

        response = send_file(
            buffer,
            download_name=f'compressed_{file.filename}',
            as_attachment=True,
            mimetype=f'image/{output_format.lower()}'
        )
        response.headers['Content-Disposition'] = f'attachment; filename=compressed_{file.filename}'
        print(f"[DEBUG] Sending file response") 
        return response

    except Exception as e:
        error_msg = str(e)
        print(f"[ERROR] Compression failed: {error_msg}\n{traceback.format_exc()}")  
        flash(f"Error compressing image: {error_msg}. Try a different file.")
        return render_template('index.html')

if __name__ == "__main__":
    app.run(debug=True)