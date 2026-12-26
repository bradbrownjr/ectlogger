import React, { useCallback, useState } from 'react';
import Cropper from 'react-easy-crop';
import type { Area } from 'react-easy-crop';
import {
  Box,
  Typography,
  Button,
  Alert,
  Stack,
  Avatar,
  CircularProgress,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Slider,
} from '@mui/material';
import DeleteIcon from '@mui/icons-material/Delete';
import PhotoCameraIcon from '@mui/icons-material/PhotoCamera';
import ImageIcon from '@mui/icons-material/Image';
import CollectionsIcon from '@mui/icons-material/Collections';
import { logoApi, LogoUses, netApi, templateApi } from '../services/api';
import LogoLibraryDialog from './logos/LogoLibraryDialog';
import UpdateOtherLogosDialog from './logos/UpdateOtherLogosDialog';
import { getErrorMessage } from '../utils/apiErrors';

// ========== NET / SCHEDULE LOGO SECTION ==========
// Upload/replace/remove control for a net's or schedule's logo, shown on the
// Basic Info tab of the net/schedule edit screen once the entity has been
// saved (an id is required -- the upload endpoint is POST /nets/{id}/logo or
// /templates/{id}/logo). Square crop, same crop-dialog pattern as
// ProfileAvatarSection.tsx, but cropShape="rect" (not "round") so a net logo
// reads as a badge, distinct from circular user avatars.
//
// Choose existing picks a logo already on the site (LogoLibraryDialog). After
// any replacement, by upload or by choosing, the manager is offered the other
// nets and schedules they can change that still show the old logo
// (UpdateOtherLogosDialog). See backend services/net_logos.py.

// Crops to a JPEG unless the source has an alpha channel (PNG/WebP), in
// which case it stays that same format -- JPEG has no alpha channel, so
// cropping a transparent logo through it flattened the transparent areas
// onto a solid black background even before the file reached the backend.
async function getCroppedImg(imageSrc: string, pixelCrop: Area, mimeType: string): Promise<Blob> {
  const outputType = mimeType === 'image/png' || mimeType === 'image/webp' ? mimeType : 'image/jpeg';
  const image = new window.Image();
  image.src = imageSrc;
  await new Promise<void>((resolve) => { image.onload = () => resolve(); });
  const canvas = document.createElement('canvas');
  canvas.width = pixelCrop.width;
  canvas.height = pixelCrop.height;
  const ctx = canvas.getContext('2d')!;
  ctx.drawImage(image, pixelCrop.x, pixelCrop.y, pixelCrop.width, pixelCrop.height, 0, 0, pixelCrop.width, pixelCrop.height);
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error('Canvas is empty')), outputType, 0.95);
  });
}

interface NetLogoSectionProps {
  entityType: 'net' | 'template';
  entityId: number;
  logoUrl: string | null | undefined;
  onLogoChange: (logoUrl: string | null) => void;
}

const NetLogoSection: React.FC<NetLogoSectionProps> = ({ entityType, entityId, logoUrl, onLogoChange }) => {
  const api = entityType === 'net' ? netApi : templateApi;
  const label = entityType === 'net' ? 'Net Logo' : 'Schedule Logo';

  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = React.useRef<HTMLInputElement>(null);

  const [cropDialogOpen, setCropDialogOpen] = useState(false);
  const [imageSrc, setImageSrc] = useState<string | null>(null);
  const [fileType, setFileType] = useState<string>('image/jpeg');
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [croppedAreaPixels, setCroppedAreaPixels] = useState<Area | null>(null);

  const [libraryOpen, setLibraryOpen] = useState(false);
  const [otherUses, setOtherUses] = useState<{ newLogoUrl: string; uses: LogoUses } | null>(null);

  // A replaced logo: offer the other nets/schedules still showing the old one.
  // Best effort -- the replacement itself has already been saved.
  const offerToUpdateOthers = async (previous: string | null | undefined, next: string | null) => {
    if (!previous || !next || previous === next) return;
    try {
      const exclude = entityType === 'net' ? { netId: entityId } : { scheduleId: entityId };
      const { data } = await logoApi.uses(previous, exclude);
      if (data.nets.length + data.schedules.length > 0) setOtherUses({ newLogoUrl: next, uses: data });
    } catch {
      /* nothing to offer */
    }
  };

  const handleChooseExisting = async (chosen: string) => {
    setLibraryOpen(false);
    setError(null);
    setUploading(true);
    const previous = logoUrl;
    try {
      await logoApi.apply(chosen, entityType === 'net' ? [entityId] : [], entityType === 'template' ? [entityId] : []);
      onLogoChange(chosen);
      await offerToUpdateOthers(previous, chosen);
    } catch (err: any) {
      setError(getErrorMessage(err, 'Could not use that logo.'));
    } finally {
      setUploading(false);
    }
  };

  const handleFileSelected = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (fileInputRef.current) fileInputRef.current.value = '';
    setFileType(file.type);
    const reader = new FileReader();
    reader.onload = () => {
      setImageSrc(reader.result as string);
      setCrop({ x: 0, y: 0 });
      setZoom(1);
      setCroppedAreaPixels(null);
      setCropDialogOpen(true);
    };
    reader.readAsDataURL(file);
  };

  const onCropComplete = useCallback((_: Area, pixels: Area) => {
    setCroppedAreaPixels(pixels);
  }, []);

  const handleCropConfirm = async () => {
    if (!imageSrc || !croppedAreaPixels) return;
    setError(null);
    setUploading(true);
    setCropDialogOpen(false);
    const previous = logoUrl;
    try {
      const blob = await getCroppedImg(imageSrc, croppedAreaPixels, fileType);
      const response = await api.uploadLogo(entityId, blob);
      onLogoChange(response.data.logo_url ?? null);
      await offerToUpdateOthers(previous, response.data.logo_url ?? null);
    } catch (err: any) {
      setError(getErrorMessage(err, 'Upload failed.'));
    } finally {
      setUploading(false);
      setImageSrc(null);
    }
  };

  const handleDelete = async () => {
    setError(null);
    setUploading(true);
    try {
      const response = await api.deleteLogo(entityId);
      onLogoChange(response.data.logo_url ?? null);
    } catch (_err: any) {
      setError('Failed to remove logo.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <>
      <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', mb: 3, p: 3, border: 1, borderColor: 'divider', borderRadius: 1 }}>
        {/* No background behind a loaded logo -- a transparent PNG/WebP should
            show as transparent here, not tinted by a placeholder color. The
            placeholder background only applies when there's no logo yet, so
            the empty-state icon still has contrast. */}
        <Avatar variant="rounded" src={logoUrl ?? undefined} sx={{ width: 96, height: 96, bgcolor: logoUrl ? 'transparent' : 'action.hover' }}>
          <ImageIcon sx={{ fontSize: 40, color: 'text.disabled' }} />
        </Avatar>
        <Typography variant="subtitle2" sx={{ mt: 2 }}>{label}</Typography>
        <Typography
          variant="body2"
          sx={{
            color: "text.secondary",
            mb: 2,
            textAlign: 'center'
          }}>
          {logoUrl ? 'Shown on cards, the check-in page, and reports' : 'Optional club or net logo'}
        </Typography>
        {error && <Alert severity="error" sx={{ mb: 1, py: 0, width: '100%' }}>{error}</Alert>}
        <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', justifyContent: 'center', gap: 1 }}>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp"
            style={{ display: 'none' }}
            onChange={handleFileSelected}
          />
          <Button
            variant="outlined"
            startIcon={uploading ? <CircularProgress size={16} /> : <PhotoCameraIcon />}
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
          >
            {logoUrl ? 'Replace Logo' : 'Upload Logo'}
          </Button>
          <Button
            variant="outlined"
            startIcon={<CollectionsIcon />}
            onClick={() => setLibraryOpen(true)}
            disabled={uploading}
          >
            Choose Existing
          </Button>
          {logoUrl && (
            <Button
              variant="outlined"
              color="error"
              startIcon={<DeleteIcon />}
              onClick={handleDelete}
              disabled={uploading}
            >
              Remove
            </Button>
          )}
        </Stack>
      </Box>

      <Dialog open={cropDialogOpen} onClose={() => setCropDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Crop {label}</DialogTitle>
        <DialogContent sx={{ p: 0 }}>
          {imageSrc && (
            <>
              {/* Checkerboard, not a solid color, behind the crop area -- a
                  solid black backdrop made a transparent source image look
                  like the transparency wasn't preserved, when it actually
                  was (the crop tool was just showing its own background
                  color through it). */}
              <Box
                sx={{
                  position: 'relative',
                  width: '100%',
                  height: 360,
                  background: 'repeating-conic-gradient(#808080 0% 25%, #bdbdbd 0% 50%) 0 0 / 20px 20px',
                }}
              >
                <Cropper
                  image={imageSrc}
                  crop={crop}
                  zoom={zoom}
                  aspect={1}
                  cropShape="rect"
                  showGrid={false}
                  onCropChange={setCrop}
                  onZoomChange={setZoom}
                  onCropComplete={onCropComplete}
                />
              </Box>
              <Box sx={{ px: 3, pt: 2, pb: 1 }}>
                <Typography variant="body2" gutterBottom sx={{
                  color: "text.secondary"
                }}>Zoom</Typography>
                <Slider
                  value={zoom}
                  min={1}
                  max={3}
                  step={0.05}
                  onChange={(_, val) => setZoom(val as number)}
                />
              </Box>
            </>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => { setCropDialogOpen(false); setImageSrc(null); }}>Cancel</Button>
          <Button variant="contained" onClick={handleCropConfirm} disabled={!croppedAreaPixels}>
            Crop &amp; Upload
          </Button>
        </DialogActions>
      </Dialog>

      <LogoLibraryDialog
        open={libraryOpen}
        currentLogoUrl={logoUrl}
        onClose={() => setLibraryOpen(false)}
        onChoose={handleChooseExisting}
      />

      {otherUses && (
        <UpdateOtherLogosDialog
          open
          newLogoUrl={otherUses.newLogoUrl}
          uses={otherUses.uses}
          onClose={() => setOtherUses(null)}
        />
      )}
    </>
  );
};

export default NetLogoSection;
