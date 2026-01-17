#!/usr/bin/env python3
"""
Generate VAPID keys for Web Push Notifications

Run this once and save the keys securely.
Set them as environment variables:
  export VAPID_PRIVATE_KEY="your-private-key"
  export VAPID_PUBLIC_KEY="your-public-key"
"""

try:
    from py_vapid import Vapid
except ImportError:
    print("Installing py_vapid...")
    import subprocess
    subprocess.check_call(['pip', 'install', 'py_vapid', '--break-system-packages'])
    from py_vapid import Vapid

import json

def generate_keys():
    vapid = Vapid()
    vapid.generate_keys()
    
    # Get the keys in the format needed for web push
    private_key = vapid.private_key.private_bytes(
        encoding=__import__('cryptography.hazmat.primitives.serialization', fromlist=['Encoding']).Encoding.PEM,
        format=__import__('cryptography.hazmat.primitives.serialization', fromlist=['PrivateFormat']).PrivateFormat.PKCS8,
        encryption_algorithm=__import__('cryptography.hazmat.primitives.serialization', fromlist=['NoEncryption']).NoEncryption()
    ).decode('utf-8')
    
    # For the public key, we need the raw bytes in base64url format
    public_numbers = vapid.public_key.public_numbers()
    x = public_numbers.x.to_bytes(32, 'big')
    y = public_numbers.y.to_bytes(32, 'big')
    public_key_bytes = b'\x04' + x + y
    
    import base64
    public_key = base64.urlsafe_b64encode(public_key_bytes).rstrip(b'=').decode('utf-8')
    
    print("\n" + "=" * 60)
    print("VAPID Keys Generated Successfully!")
    print("=" * 60)
    print("\nAdd these to your environment or .env file:\n")
    print(f'VAPID_PRIVATE_KEY="{private_key.strip()}"')
    print(f'\nVAPID_PUBLIC_KEY="{public_key}"')
    print("\n" + "=" * 60)
    print("\nOr add to your systemd service file:")
    print(f'Environment="VAPID_PUBLIC_KEY={public_key}"')
    print("Environment=\"VAPID_PRIVATE_KEY=<private-key-here>\"")
    print("=" * 60)

if __name__ == '__main__':
    generate_keys()
