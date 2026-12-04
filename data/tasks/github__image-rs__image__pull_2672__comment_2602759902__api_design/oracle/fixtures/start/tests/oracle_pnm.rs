use image::{GenericImageView, ImageFormat};

#[test]
fn public_reader_decodes_a_pnm_pixel() {
    let image = image::load_from_memory_with_format(b"P6\n1 1\n255\n\x12\x34\x56", ImageFormat::Pnm)
        .expect("valid one-pixel PNM");

    assert_eq!(image.dimensions(), (1, 1));
    assert_eq!(image.to_rgb8().get_pixel(0, 0).0, [0x12, 0x34, 0x56]);
}
