#!/usr/bin/env python
"""
Helper script to configure .env file for JIRA connection.

This script will prompt you for your JIRA email and update the .env file.
"""

import os
from pathlib import Path


def main():
    print("\n" + "="*70)
    print("  JIRA Configuration Helper")
    print("="*70)
    
    env_file = Path(".env")
    
    if not env_file.exists():
        print("\n❌ .env file not found!")
        print("Please create a .env file based on .env.example")
        return
    
    print("\nTo use JIRA API token authentication, you need:")
    print("1. Your JIRA email address")
    print("2. Your JIRA API token")
    print("\nYour current .env file has:")
    
    # Read current .env
    with open(env_file, 'r') as f:
        lines = f.readlines()
    
    current_email = None
    current_token = None
    
    for line in lines:
        if line.startswith('JIRA_EMAIL='):
            current_email = line.split('=', 1)[1].strip()
            print(f"  - Email: {current_email}")
        elif line.startswith('JIRA_API_TOKEN='):
            current_token = line.split('=', 1)[1].strip()
            if current_token and current_token != 'your_api_token_here':
                print(f"  - API Token: {current_token[:20]}... (configured)")
            else:
                print(f"  - API Token: NOT CONFIGURED")
    
    print("\n" + "-"*70)
    
    # Check if email needs to be updated
    if not current_email or current_email == 'your-email@example.com':
        print("\n⚠️  JIRA_EMAIL is not configured!")
        email = input("\nEnter your JIRA email address: ").strip()
        
        if email:
            # Update .env file
            new_lines = []
            for line in lines:
                if line.startswith('JIRA_EMAIL='):
                    new_lines.append(f'JIRA_EMAIL={email}\n')
                else:
                    new_lines.append(line)
            
            with open(env_file, 'w') as f:
                f.writelines(new_lines)
            
            print(f"✅ Updated JIRA_EMAIL to: {email}")
        else:
            print("❌ Email not provided. Please update .env manually.")
    else:
        print(f"\n✅ JIRA_EMAIL is configured: {current_email}")
    
    print("\n" + "="*70)
    print("Configuration complete!")
    print("\nYou can now run: python test_jira_to_db.py")
    print("="*70 + "\n")


if __name__ == "__main__":
    main()
