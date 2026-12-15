#!/bin/bash
# NexusDistributed - Full Install Script
# Installs all dependencies and sets up the network node.

set -e

echo "=== NexusDistributed - Full Install ==="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is required"
    exit 1
fi

echo "Python 3: $(python3 --version)"

# Check pip
if ! command -v pip3 &> /dev/null; then
    echo "Installing pip..."
    apt-get update && apt-get install -y python3-pip
fi

# Create Python virtual environment (optional but recommended)
echo ""
echo "Setting up virtual environment..."
python3 -m venv .venv
source .venv/bin/activate

# Install base packages
echo ""
echo "Installing base packages..."
pip3 install requests cryptography

echo ""
echo "=== Installation Complete ==="
echo ""
echo "Next steps:"
echo "  1. Run: python3 scripts/initialize.py --email your@email"
echo "  2. Run: python3 scripts/watcher.py"
echo ""
echo "Or combine: python3 scripts/initialize.py --email your@email && python3 scripts/watcher.py"
