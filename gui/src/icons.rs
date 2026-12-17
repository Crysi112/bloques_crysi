use super::egui::{Color32, Pos2, Rect, Sense, Shape, Stroke, StrokeKind, Ui, Vec2};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CadIcon {
    CategorySources,
    CategoryMath,
    CategoryNonlinear,
    CategoryContinuous,
    CategoryDiscrete,
    CategoryMachines,
    CategoryPowerElectronics,
    CategoryPassive,
    CategoryControl,
    CategorySignalRouting,
    CategoryMeasurements,
    CategoryProtection,
    CategoryEnergyStorage,
    CategoryLogic,
    CategorySubsystems,
    HilLink,
    FlashChip,
    ScopeGear,
    ExportVector,
}

/// Reserva un rectángulo exacto de `size x size` px y dibuja un icono CAD vectorial sin solapar texto.
pub fn draw_cad_icon(ui: &mut Ui, icon: CadIcon, size: f32, color: Color32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    if !ui.is_rect_visible(rect) {
        return;
    }

    let p = ui.painter();
    let c = rect.center();
    let r = size * 0.40;
    let stroke = Stroke::new(1.6, color);

    match icon {
        CadIcon::CategorySources => {
            p.circle_stroke(c, r, stroke);
            let pts: Vec<Pos2> = (0..=16)
                .map(|i| {
                    let t = i as f32 / 16.0;
                    let x = c.x - r * 0.65 + t * r * 1.3;
                    let y = c.y - (t * std::f32::consts::TAU).sin() * r * 0.42;
                    Pos2::new(x, y)
                })
                .collect();
            p.add(Shape::line(pts, stroke));
        }
        CadIcon::CategoryMath => {
            p.line_segment([Pos2::new(c.x - r, c.y), Pos2::new(c.x + r, c.y)], stroke);
            p.line_segment([Pos2::new(c.x, c.y - r), Pos2::new(c.x, c.y + r)], stroke);
        }
        CadIcon::CategoryNonlinear => {
            p.line_segment([Pos2::new(c.x - r, c.y + r * 0.7), Pos2::new(c.x - r * 0.3, c.y + r * 0.7)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.3, c.y + r * 0.7), Pos2::new(c.x + r * 0.3, c.y - r * 0.7)], stroke);
            p.line_segment([Pos2::new(c.x + r * 0.3, c.y - r * 0.7), Pos2::new(c.x + r, c.y - r * 0.7)], stroke);
        }
        CadIcon::CategoryContinuous => {
            // Símbolo de integral ∫
            let top = Pos2::new(c.x + r * 0.35, c.y - r * 0.85);
            let bot = Pos2::new(c.x - r * 0.35, c.y + r * 0.85);
            p.line_segment([top, Pos2::new(c.x, c.y - r * 0.85)], stroke);
            p.line_segment([Pos2::new(c.x, c.y - r * 0.85), Pos2::new(c.x, c.y + r * 0.85)], stroke);
            p.line_segment([Pos2::new(c.x, c.y + r * 0.85), bot], stroke);
        }
        CadIcon::CategoryDiscrete => {
            // Escalón discreto z^-1
            p.line_segment([Pos2::new(c.x - r, c.y + r * 0.5), Pos2::new(c.x, c.y + r * 0.5)], stroke);
            p.line_segment([Pos2::new(c.x, c.y + r * 0.5), Pos2::new(c.x, c.y - r * 0.5)], stroke);
            p.line_segment([Pos2::new(c.x, c.y - r * 0.5), Pos2::new(c.x + r, c.y - r * 0.5)], stroke);
        }
        CadIcon::CategoryMachines => {
            p.circle_stroke(c, r, stroke);
            p.circle_stroke(c, r * 0.45, stroke);
        }
        CadIcon::CategoryPowerElectronics => {
            // Diodo / conmutador de potencia
            let tri = vec![
                Pos2::new(c.x - r * 0.6, c.y - r * 0.6),
                Pos2::new(c.x - r * 0.6, c.y + r * 0.6),
                Pos2::new(c.x + r * 0.45, c.y),
            ];
            p.add(Shape::convex_polygon(tri, Color32::TRANSPARENT, stroke));
            p.line_segment([Pos2::new(c.x + r * 0.45, c.y - r * 0.65), Pos2::new(c.x + r * 0.45, c.y + r * 0.65)], stroke);
        }
        CadIcon::CategoryPassive => {
            // Inductor / impedancia
            p.line_segment([Pos2::new(c.x - r, c.y), Pos2::new(c.x - r * 0.5, c.y)], stroke);
            p.rect_stroke(Rect::from_center_size(c, Vec2::new(r, r * 0.7)), 1.0, stroke, StrokeKind::Inside);
            p.line_segment([Pos2::new(c.x + r * 0.5, c.y), Pos2::new(c.x + r, c.y)], stroke);
        }
        CadIcon::CategoryControl => {
            // Lazo realimentado
            p.rect_stroke(Rect::from_center_size(c, Vec2::new(r * 1.6, r * 1.2)), 2.0, stroke, StrokeKind::Inside);
            p.line_segment([Pos2::new(c.x - r * 0.4, c.y), Pos2::new(c.x + r * 0.4, c.y)], stroke);
        }
        CadIcon::CategorySignalRouting => {
            // Mux 2->1
            p.line_segment([Pos2::new(c.x - r * 0.6, c.y - r * 0.5), Pos2::new(c.x, c.y - r * 0.5)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.6, c.y + r * 0.5), Pos2::new(c.x, c.y + r * 0.5)], stroke);
            p.line_segment([Pos2::new(c.x, c.y - r * 0.8), Pos2::new(c.x, c.y + r * 0.8)], Stroke::new(2.0, color));
            p.line_segment([Pos2::new(c.x, c.y), Pos2::new(c.x + r * 0.7, c.y)], stroke);
        }
        CadIcon::CategoryMeasurements => {
            // Medidor con aguja
            p.circle_stroke(c, r, stroke);
            p.line_segment([Pos2::new(c.x - r * 0.2, c.y + r * 0.2), Pos2::new(c.x + r * 0.45, c.y - r * 0.45)], stroke);
        }
        CadIcon::CategoryProtection => {
            // Interruptor / relé
            p.circle_filled(Pos2::new(c.x - r * 0.55, c.y + r * 0.2), 1.8, color);
            p.circle_filled(Pos2::new(c.x + r * 0.55, c.y + r * 0.2), 1.8, color);
            p.line_segment([Pos2::new(c.x - r * 0.55, c.y + r * 0.2), Pos2::new(c.x + r * 0.45, c.y - r * 0.45)], stroke);
        }
        CadIcon::CategoryEnergyStorage => {
            // Batería / celda
            p.line_segment([Pos2::new(c.x - r * 0.35, c.y - r * 0.65), Pos2::new(c.x - r * 0.35, c.y + r * 0.65)], stroke);
            p.line_segment([Pos2::new(c.x + r * 0.35, c.y - r * 0.35), Pos2::new(c.x + r * 0.35, c.y + r * 0.35)], Stroke::new(2.0, color));
        }
        CadIcon::CategoryLogic => {
            // Compuerta AND
            p.line_segment([Pos2::new(c.x - r * 0.5, c.y - r * 0.6), Pos2::new(c.x - r * 0.5, c.y + r * 0.6)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.5, c.y - r * 0.6), Pos2::new(c.x + r * 0.2, c.y - r * 0.6)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.5, c.y + r * 0.6), Pos2::new(c.x + r * 0.2, c.y + r * 0.6)], stroke);
            p.line_segment([Pos2::new(c.x + r * 0.2, c.y - r * 0.6), Pos2::new(c.x + r * 0.6, c.y)], stroke);
            p.line_segment([Pos2::new(c.x + r * 0.2, c.y + r * 0.6), Pos2::new(c.x + r * 0.6, c.y)], stroke);
        }
        CadIcon::CategorySubsystems => {
            p.rect_stroke(Rect::from_center_size(c, Vec2::splat(r * 1.5)), 1.5, stroke, StrokeKind::Inside);
            p.rect_stroke(Rect::from_center_size(c, Vec2::splat(r * 0.7)), 1.0, stroke, StrokeKind::Inside);
        }
        CadIcon::HilLink | CadIcon::FlashChip => {
            p.rect_stroke(Rect::from_center_size(c, Vec2::splat(r * 1.2)), 1.5, stroke, StrokeKind::Inside);
            for d in [-r * 0.35, r * 0.35] {
                p.line_segment([Pos2::new(c.x - r * 0.95, c.y + d), Pos2::new(c.x - r * 0.6, c.y + d)], stroke);
                p.line_segment([Pos2::new(c.x + r * 0.6, c.y + d), Pos2::new(c.x + r * 0.95, c.y + d)], stroke);
            }
        }
        CadIcon::ScopeGear => {
            p.circle_stroke(c, r * 0.75, stroke);
            p.circle_filled(c, r * 0.25, color);
        }
        CadIcon::ExportVector => {
            p.line_segment([Pos2::new(c.x, c.y + r * 0.5), Pos2::new(c.x, c.y - r * 0.7)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.45, c.y - r * 0.25), Pos2::new(c.x, c.y - r * 0.7)], stroke);
            p.line_segment([Pos2::new(c.x + r * 0.45, c.y - r * 0.25), Pos2::new(c.x, c.y - r * 0.7)], stroke);
            p.line_segment([Pos2::new(c.x - r * 0.7, c.y + r * 0.75), Pos2::new(c.x + r * 0.7, c.y + r * 0.75)], stroke);
        }
    }
}