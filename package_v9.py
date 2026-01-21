import zipfile
import os

def zip_project(source_dir, output_filename):
    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(source_dir):
            # Exclude directories
            dirs[:] = [d for d in dirs if d not in ['__pycache__', '.git', '.idea', 'venv', 'node_modules', '.gemini', 'tmp']]
            
            for file in files:
                if file.endswith('.pyc') or file.endswith('.log') or file.endswith('.zip') or file.startswith('.env'):
                    continue
                
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, source_dir)
                zipf.write(file_path, arcname)
                
    print(f"Successfully created {output_filename}")

if __name__ == "__main__":
    # Zip the current directory into the parent directory
    source = "."
    output = "../prodactions v9.zip"
    zip_project(source, output)
