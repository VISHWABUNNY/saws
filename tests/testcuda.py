# import torch
# print(torch.cuda.is_available())
# print(torch.cuda.device_count())
# print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu")
import torch

print("CUDA available:", torch.cuda.is_available())
print("Device:", torch.cuda.get_device_name(0))

# Create a tensor on GPU
x = torch.tensor([1.0, 2.0, 3.0], device='cuda')
print("Tensor X:", x)

# Perform a GPU operation
y = x * 5
print("Tensor Y = X * 5:", y)

# Move result back to CPU
print("Y on CPU:", y.cpu())
