from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import json
import uuid
import pickle
import base64
import zlib
import gzip
import struct
import marshal
import binascii
from io import BytesIO

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

UPLOAD_FOLDER = os.path.join(os.getcwd(), 'uploads')
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

# In-memory storage for simplicity, replace with a database for production
files_data = {}

SUPPORTED_EXTENSIONS = {
    '.json': 'json',
    '.save': 'renpy',
    '.rpgsave': 'rpgmaker_mv',
    '.rmmzsave': 'rpgmaker_mz',
    '.rvdata2': 'rpgmaker_vx_ace',
    '.rvdata': 'rpgmaker_vx',
    '.rxdata': 'rpgmaker_xp',
    '.dat': 'unity',
    '.data': 'unity',
    '.sav': 'generic',
    '.nson': 'naninovel',
}

def parse_json_file(filepath):
    """Parse JSON save files"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return {'success': True, 'type': 'json', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'JSON parsing error: {str(e)}', 'editable': False}

def parse_renpy_file(filepath):
    """Parse Ren'Py save files (Python pickle format)"""
    try:
        with open(filepath, 'rb') as f:
            # Ren'Py saves are typically pickled Python objects
            data = pickle.load(f)
        
        # Convert to JSON-serializable format
        json_data = convert_to_json_serializable(data)
        return {'success': True, 'type': 'renpy', 'data': json_data, 'editable': True, 'original_data': data}
    except Exception as e:
        return {'success': False, 'error': f'Ren\'Py parsing error: {str(e)}', 'editable': False}

def parse_rpgmaker_mv_file(filepath):
    """Parse RPG Maker MV save files (Base64 + JSON)"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read().strip()
        
        # RPG Maker MV saves are typically Base64 encoded JSON
        try:
            # Try direct JSON first
            data = json.loads(content)
        except:
            # Try Base64 decoding
            decoded = base64.b64decode(content).decode('utf-8')
            data = json.loads(decoded)
        
        return {'success': True, 'type': 'rpgmaker_mv', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'RPG Maker MV parsing error: {str(e)}', 'editable': False}

def parse_rpgmaker_mz_file(filepath):
    """Parse RPG Maker MZ save files (similar to MV but with different structure)"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read().strip()
        
        # RPG Maker MZ saves are similar to MV but may have different encoding
        try:
            # Try direct JSON first
            data = json.loads(content)
        except:
            # Try Base64 decoding
            decoded = base64.b64decode(content).decode('utf-8')
            data = json.loads(decoded)
        
        return {'success': True, 'type': 'rpgmaker_mz', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'RPG Maker MZ parsing error: {str(e)}', 'editable': False}

def parse_rpgmaker_marshal_file(filepath, file_type):
    """Parse RPG Maker VX/VX Ace/XP files (Ruby Marshal format)"""
    try:
        with open(filepath, 'rb') as f:
            content = f.read()
        
        # Ruby Marshal format - simplified parser
        # This is a basic implementation, real Ruby Marshal is complex
        try:
            # Try to parse as Ruby Marshal (simplified)
            data = parse_ruby_marshal_simple(content)
        except:
            # Fallback to hex view for complex marshal data
            data = {
                'hex_data': binascii.hexlify(content).decode('ascii'),
                'size': len(content),
                'note': 'Complex Ruby Marshal data - showing hex representation'
            }
        
        return {'success': True, 'type': file_type, 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'RPG Maker {file_type} parsing error: {str(e)}', 'editable': False}

def parse_unity_file(filepath):
    """Parse Unity save files (serialized C# objects)"""
    try:
        with open(filepath, 'rb') as f:
            content = f.read()
        
        # Try to detect if it's JSON first
        try:
            text_content = content.decode('utf-8')
            data = json.loads(text_content)
            return {'success': True, 'type': 'unity', 'data': data, 'editable': True}
        except:
            pass
        
        # Try to detect if it's compressed
        try:
            decompressed = gzip.decompress(content)
            text_content = decompressed.decode('utf-8')
            data = json.loads(text_content)
            return {'success': True, 'type': 'unity', 'data': data, 'editable': True, 'compressed': True}
        except:
            pass
        
        # Fallback to hex view for binary Unity data
        data = {
            'hex_data': binascii.hexlify(content).decode('ascii'),
            'size': len(content),
            'note': 'Binary Unity save data - showing hex representation'
        }
        
        return {'success': True, 'type': 'unity', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'Unity parsing error: {str(e)}', 'editable': False}

def parse_generic_file(filepath):
    """Parse generic save files"""
    try:
        # Try text first
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Try JSON
            try:
                data = json.loads(content)
                return {'success': True, 'type': 'generic', 'data': data, 'editable': True}
            except:
                # Plain text
                data = {'text_content': content}
                return {'success': True, 'type': 'generic', 'data': data, 'editable': True}
        except:
            # Binary file - show hex
            with open(filepath, 'rb') as f:
                content = f.read()
            
            data = {
                'hex_data': binascii.hexlify(content).decode('ascii'),
                'size': len(content),
                'note': 'Binary save data - showing hex representation'
            }
            return {'success': True, 'type': 'generic', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'Generic parsing error: {str(e)}', 'editable': False}

def parse_naninovel_file(filepath):
    """Parse NaniNovel save files (JSON-like with compression)"""
    try:
        with open(filepath, 'rb') as f:
            content = f.read()
        
        # Try direct JSON first
        try:
            text_content = content.decode('utf-8')
            data = json.loads(text_content)
            return {'success': True, 'type': 'naninovel', 'data': data, 'editable': True}
        except:
            pass
        
        # Try decompression
        try:
            decompressed = zlib.decompress(content)
            text_content = decompressed.decode('utf-8')
            data = json.loads(text_content)
            return {'success': True, 'type': 'naninovel', 'data': data, 'editable': True, 'compressed': True}
        except:
            pass
        
        # Try Base64 decoding
        try:
            decoded = base64.b64decode(content)
            text_content = decoded.decode('utf-8')
            data = json.loads(text_content)
            return {'success': True, 'type': 'naninovel', 'data': data, 'editable': True, 'base64_encoded': True}
        except:
            pass
        
        # Fallback to hex view
        data = {
            'hex_data': binascii.hexlify(content).decode('ascii'),
            'size': len(content),
            'note': 'NaniNovel save data - showing hex representation'
        }
        
        return {'success': True, 'type': 'naninovel', 'data': data, 'editable': True}
    except Exception as e:
        return {'success': False, 'error': f'NaniNovel parsing error: {str(e)}', 'editable': False}

def parse_ruby_marshal_simple(data):
    """Simplified Ruby Marshal parser - handles basic types only"""
    if len(data) < 2:
        raise ValueError("Invalid Marshal data")
    
    # Check Marshal version
    if data[0] != 4 or data[1] != 8:
        raise ValueError("Unsupported Marshal version")
    
    # This is a very simplified parser - real Ruby Marshal is much more complex
    # For now, return a hex representation with some basic structure detection
    return {
        'marshal_version': f"{data[0]}.{data[1]}",
        'hex_data': binascii.hexlify(data[2:]).decode('ascii'),
        'size': len(data),
        'note': 'Ruby Marshal data - simplified parsing'
    }

def convert_to_json_serializable(obj):
    """Convert Python objects to JSON-serializable format"""
    if isinstance(obj, dict):
        return {str(k): convert_to_json_serializable(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [convert_to_json_serializable(item) for item in obj]
    elif isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    else:
        return str(obj)  # Convert complex objects to string representation

def parse_file(filepath, file_type):
    """Main file parsing function"""
    parsers = {
        'json': parse_json_file,
        'renpy': parse_renpy_file,
        'rpgmaker_mv': parse_rpgmaker_mv_file,
        'rpgmaker_mz': parse_rpgmaker_mz_file,
        'rpgmaker_vx_ace': lambda fp: parse_rpgmaker_marshal_file(fp, 'rpgmaker_vx_ace'),
        'rpgmaker_vx': lambda fp: parse_rpgmaker_marshal_file(fp, 'rpgmaker_vx'),
        'rpgmaker_xp': lambda fp: parse_rpgmaker_marshal_file(fp, 'rpgmaker_xp'),
        'unity': parse_unity_file,
        'generic': parse_generic_file,
        'naninovel': parse_naninovel_file,
    }
    
    parser = parsers.get(file_type)
    if parser:
        return parser(filepath)
    else:
        return {'success': False, 'error': f'No parser available for file type: {file_type}', 'editable': False}

def write_file(file_info, new_data):
    """Write modified data back to file"""
    file_type = file_info['file_type']
    filepath = file_info['filepath']
    
    try:
        if file_type == 'json':
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(new_data, f, indent=2, ensure_ascii=False)
        
        elif file_type == 'renpy':
            # For Ren'Py, we need to pickle the data back
            if 'original_data' in file_info:
                # Try to reconstruct the original object structure
                with open(filepath, 'wb') as f:
                    pickle.dump(new_data, f)
            else:
                with open(filepath, 'wb') as f:
                    pickle.dump(new_data, f)
        
        elif file_type in ['rpgmaker_mv', 'rpgmaker_mz']:
            # For RPG Maker MV/MZ, encode as Base64 JSON
            json_str = json.dumps(new_data, ensure_ascii=False)
            encoded = base64.b64encode(json_str.encode('utf-8')).decode('ascii')
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(encoded)
        
        elif file_type in ['rpgmaker_vx_ace', 'rpgmaker_vx', 'rpgmaker_xp']:
            # For Ruby Marshal files, this is complex - for now, save as JSON
            json_filepath = filepath + '.json'
            with open(json_filepath, 'w', encoding='utf-8') as f:
                json.dump(new_data, f, indent=2, ensure_ascii=False)
            return json_filepath
        
        elif file_type == 'unity':
            # For Unity files, try to maintain original format
            if 'compressed' in file_info and file_info['compressed']:
                json_str = json.dumps(new_data, ensure_ascii=False)
                compressed = gzip.compress(json_str.encode('utf-8'))
                with open(filepath, 'wb') as f:
                    f.write(compressed)
            else:
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(new_data, f, indent=2, ensure_ascii=False)
        
        elif file_type == 'naninovel':
            # For NaniNovel files, try to maintain original format
            json_str = json.dumps(new_data, ensure_ascii=False)
            if 'compressed' in file_info and file_info['compressed']:
                compressed = zlib.compress(json_str.encode('utf-8'))
                with open(filepath, 'wb') as f:
                    f.write(compressed)
            elif 'base64_encoded' in file_info and file_info['base64_encoded']:
                encoded = base64.b64encode(json_str.encode('utf-8'))
                with open(filepath, 'wb') as f:
                    f.write(encoded)
            else:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(json_str)
        
        elif file_type == 'generic':
            # For generic files, save as JSON
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(new_data, f, indent=2, ensure_ascii=False)
        
        else:
            raise ValueError(f"Writing not supported for file type: {file_type}")
        
        return filepath
    
    except Exception as e:
        raise Exception(f"Error writing {file_type} file: {str(e)}")

@app.route('/api/save-editor/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if file.content_length == 0:
        return jsonify({'error': 'Empty file'}), 400

    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in SUPPORTED_EXTENSIONS:
        return jsonify({'error': f'Unsupported file extension: {file_ext}'}), 400

    file_id = str(uuid.uuid4())
    filename = file.filename
    filepath = os.path.join(UPLOAD_FOLDER, file_id + file_ext)
    file.save(filepath)

    file_type = SUPPORTED_EXTENSIONS[file_ext]
    parse_result = parse_file(filepath, file_type)

    if parse_result['success']:
        files_data[file_id] = {
            'filename': filename,
            'filepath': filepath,
            'file_type': file_type,
            'data': parse_result['data'],
            'original_parse_result': parse_result
        }
        return jsonify({
            'file_id': file_id, 
            'filename': filename, 
            'file_type': file_type, 
            'parse_result': parse_result
        }), 200
    else:
        os.remove(filepath)  # Clean up uploaded file if parsing fails
        return jsonify({'error': parse_result['error']}), 400

@app.route('/api/save-editor/file/<file_id>/update', methods=['POST'])
def update_file(file_id):
    if file_id not in files_data:
        return jsonify({'error': 'File not found'}), 404
    
    try:
        new_data = request.json.get('data')
        if new_data is None:
            return jsonify({'error': 'No data provided for update'}), 400
        
        files_data[file_id]['data'] = new_data
        return jsonify({'message': 'File updated successfully'}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/save-editor/file/<file_id>/download', methods=['GET'])
def download_file(file_id):
    if file_id not in files_data:
        return jsonify({'error': 'File not found'}), 404
    
    file_info = files_data[file_id]
    data_to_save = file_info['data']
    
    try:
        # Create a modified file
        modified_filepath = write_file(file_info, data_to_save)
        
        # Send the file
        directory = os.path.dirname(modified_filepath)
        filename = os.path.basename(modified_filepath)
        download_name = f'modified_{file_info["filename"]}'
        
        return send_from_directory(
            directory, 
            filename, 
            as_attachment=True, 
            download_name=download_name
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/save-editor/supported-formats', methods=['GET'])
def get_supported_formats():
    formats = []
    for ext, file_type in SUPPORTED_EXTENSIONS.items():
        formats.append({
            'extension': ext,
            'type': file_type,
            'description': get_format_description(file_type)
        })
    return jsonify({'formats': formats})

def get_format_description(file_type):
    descriptions = {
        'json': 'JSON save files',
        'renpy': 'Ren\'Py visual novel saves',
        'rpgmaker_mv': 'RPG Maker MV save files',
        'rpgmaker_mz': 'RPG Maker MZ save files',
        'rpgmaker_vx_ace': 'RPG Maker VX Ace save files',
        'rpgmaker_vx': 'RPG Maker VX save files',
        'rpgmaker_xp': 'RPG Maker XP save files',
        'unity': 'Unity game save files',
        'generic': 'Generic save files',
        'naninovel': 'NaniNovel save files',
    }
    return descriptions.get(file_type, 'Unknown format')

@app.route('/')
def serve_index():
    return "Enhanced Save Editor Backend is running. This API server supports comprehensive parsing for multiple game save formats."

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)

