"""
Image preprocessing module for enhancing scanned PDF quality
"""
import cv2
import numpy as np
from PIL import Image
from typing import Union, Tuple
import logging

from config import (
    ENABLE_CONTRAST_ENHANCEMENT,
    ENABLE_NOISE_REDUCTION,
    ENABLE_SHARPENING,
    ENABLE_DESKEW,
    ENABLE_BINARIZATION,
    CLAHE_CLIP_LIMIT,
    CLAHE_TILE_GRID_SIZE,
    BILATERAL_FILTER_D,
    BILATERAL_FILTER_SIGMA_COLOR,
    BILATERAL_FILTER_SIGMA_SPACE,
    SHARPEN_AMOUNT,
    SHARPEN_RADIUS,
    SHARPEN_THRESHOLD
)

logger = logging.getLogger(__name__)


class ImagePreprocessor:
    """Preprocess scanned images to improve OCR accuracy"""
    
    def __init__(self):
        """Initialize the preprocessor"""
        self.preprocessing_steps = []
        
    def preprocess(self, image: Union[Image.Image, np.ndarray], 
                   return_pil: bool = True) -> Union[Image.Image, np.ndarray]:
        """
        Apply all enabled preprocessing steps to the image
        
        Args:
            image: Input image (PIL Image or numpy array)
            return_pil: If True, return PIL Image, else return numpy array
            
        Returns:
            Preprocessed image
        """
        # Convert to numpy array if PIL Image
        if isinstance(image, Image.Image):
            img_array = np.array(image)
        else:
            img_array = image.copy()
        
        # Convert to BGR if RGB (OpenCV uses BGR)
        if len(img_array.shape) == 3 and img_array.shape[2] == 3:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
        
        logger.info("Starting image preprocessing...")
        
        # Apply preprocessing steps
        if ENABLE_DESKEW:
            img_array = self._deskew(img_array)
            logger.debug("Applied deskewing")
        
        if ENABLE_NOISE_REDUCTION:
            img_array = self._reduce_noise(img_array)
            logger.debug("Applied noise reduction")
        
        if ENABLE_CONTRAST_ENHANCEMENT:
            img_array = self._enhance_contrast(img_array)
            logger.debug("Applied contrast enhancement")
        
        if ENABLE_SHARPENING:
            img_array = self._sharpen(img_array)
            logger.debug("Applied sharpening")
        
        if ENABLE_BINARIZATION:
            img_array = self._binarize(img_array)
            logger.debug("Applied binarization")
        
        logger.info("Preprocessing completed")
        
        # Convert back to RGB for PIL
        if len(img_array.shape) == 3 and img_array.shape[2] == 3:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_BGR2RGB)
        
        # Convert to PIL Image if requested
        if return_pil:
            return Image.fromarray(img_array)
        else:
            return img_array
    
    def _deskew(self, image: np.ndarray) -> np.ndarray:
        """
        Automatically detect and correct image skew/rotation
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Deskewed image
        """
        # Convert to grayscale if needed
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # Apply binary threshold
        thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
        
        # Find contours
        coords = np.column_stack(np.where(thresh > 0))
        
        if len(coords) == 0:
            return image
        
        # Calculate skew angle
        angle = cv2.minAreaRect(coords)[-1]
        
        # Correct angle
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        
        # Only correct if angle is significant (> 0.5 degrees)
        if abs(angle) > 0.5:
            # Get image dimensions
            (h, w) = image.shape[:2]
            center = (w // 2, h // 2)
            
            # Perform rotation
            rotation_matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(image, rotation_matrix, (w, h),
                                    flags=cv2.INTER_CUBIC,
                                    borderMode=cv2.BORDER_REPLICATE)
            
            logger.debug(f"Deskewed image by {angle:.2f} degrees")
            return rotated
        
        return image
    
    def _reduce_noise(self, image: np.ndarray) -> np.ndarray:
        """
        Reduce noise using bilateral filtering (preserves edges)
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Denoised image
        """
        denoised = cv2.bilateralFilter(
            image,
            d=BILATERAL_FILTER_D,
            sigmaColor=BILATERAL_FILTER_SIGMA_COLOR,
            sigmaSpace=BILATERAL_FILTER_SIGMA_SPACE
        )
        return denoised
    
    def _enhance_contrast(self, image: np.ndarray) -> np.ndarray:
        """
        Enhance contrast using CLAHE (Contrast Limited Adaptive Histogram Equalization)
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Contrast-enhanced image
        """
        # Convert to LAB color space
        if len(image.shape) == 3:
            lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
        else:
            l = image.copy()
        
        # Apply CLAHE to L channel
        clahe = cv2.createCLAHE(
            clipLimit=CLAHE_CLIP_LIMIT,
            tileGridSize=CLAHE_TILE_GRID_SIZE
        )
        l = clahe.apply(l)
        
        # Merge channels back
        if len(image.shape) == 3:
            lab = cv2.merge([l, a, b])
            enhanced = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        else:
            enhanced = l
        
        return enhanced
    
    def _sharpen(self, image: np.ndarray) -> np.ndarray:
        """
        Sharpen the image to improve text clarity
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Sharpened image
        """
        # Create sharpening kernel
        kernel = np.array([[-1, -1, -1],
                          [-1,  9, -1],
                          [-1, -1, -1]])
        
        sharpened = cv2.filter2D(image, -1, kernel)
        
        # Blend original and sharpened based on SHARPEN_AMOUNT
        alpha = SHARPEN_AMOUNT / 2.0
        beta = 1.0 - alpha
        sharpened = cv2.addWeighted(image, beta, sharpened, alpha, 0)
        
        return sharpened
    
    def _binarize(self, image: np.ndarray) -> np.ndarray:
        """
        Convert image to binary (black and white) using adaptive thresholding
        
        Args:
            image: Input image as numpy array
            
        Returns:
            Binarized image
        """
        # Convert to grayscale if needed
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # Apply adaptive thresholding
        binary = cv2.adaptiveThreshold(
            gray,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            blockSize=11,
            C=2
        )
        
        # Convert back to 3-channel if original was color
        if len(image.shape) == 3:
            binary = cv2.cvtColor(binary, cv2.COLOR_GRAY2BGR)
        
        return binary
    
    def resize_for_optimal_ocr(self, image: Image.Image, 
                               target_height: int = 2000) -> Image.Image:
        """
        Resize image to optimal height for OCR while maintaining aspect ratio
        
        Args:
            image: Input PIL Image
            target_height: Target height in pixels (default 2000)
            
        Returns:
            Resized PIL Image
        """
        width, height = image.size
        
        if height < target_height:
            # Upscale if too small
            scale_factor = target_height / height
            new_width = int(width * scale_factor)
            resized = image.resize((new_width, target_height), Image.Resampling.LANCZOS)
            logger.debug(f"Upscaled image from {width}x{height} to {new_width}x{target_height}")
            return resized
        elif height > target_height * 2:
            # Downscale if too large
            scale_factor = target_height / height
            new_width = int(width * scale_factor)
            resized = image.resize((new_width, target_height), Image.Resampling.LANCZOS)
            logger.debug(f"Downscaled image from {width}x{height} to {new_width}x{target_height}")
            return resized
        
        return image


# Create global preprocessor instance
preprocessor = ImagePreprocessor()
