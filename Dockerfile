FROM runpod/pytorch:2.4.0-py3.11-cuda12.4.1-devel-ubuntu22.04

WORKDIR /

# Install Chrome Unstable
RUN apt-get update && apt-get install -y wget curl gnupg && \
    curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | gpg --dearmor -o /etc/apt/trusted.gpg.d/google.gpg && \
    echo "deb [arch=amd64 signed-by=/etc/apt/trusted.gpg.d/google.gpg] https://dl.google.com/linux/chrome/deb/ stable main" | tee /etc/apt/sources.list.d/google-chrome.list && \
    apt-get update && \
    apt-get install -y google-chrome-unstable

# Install Vulkan dependencies
RUN apt-get install -y libvulkan1 vulkan-tools libxext6 libegl1 && \
    ldconfig

# Vulkan environment
ENV VK_ICD_FILENAMES=/etc/vulkan/icd.d/nvidia_icd.json
ENV LD_LIBRARY_PATH=/usr/lib/x86_64-linux-gnu:/usr/local/nvidia/lib:/usr/local/nvidia/lib64:$LD_LIBRARY_PATH

# Install Python dependencies
RUN pip install --no-cache-dir runpod websockets

# Copy application files
COPY handler.py /
COPY browser_shell.htm /
COPY ["Local State", "/headless_chrome_data/"]
COPY ["OptGuideOnDeviceModel", "/headless_chrome_data/OptGuideOnDeviceModel"]

CMD ["python3", "-u", "handler.py"]
