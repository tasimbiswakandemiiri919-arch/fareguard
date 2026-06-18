CREATE DATABASE IF NOT EXISTS fareguard;
USE fareguard;

CREATE TABLE IF NOT EXISTS routes (
    route_id INT AUTO_INCREMENT PRIMARY KEY,
    route_name VARCHAR(100) NOT NULL,
    origin VARCHAR(100) NOT NULL,
    destination VARCHAR(100) NOT NULL,
    official_fare DECIMAL(6,2) NOT NULL,
    student_fare DECIMAL(6,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS kombis (
    kombi_id INT AUTO_INCREMENT PRIMARY KEY,
    registration VARCHAR(20) UNIQUE NOT NULL,
    driver_name VARCHAR(100) NOT NULL,
    route_id INT NOT NULL,
    status ENUM('Active', 'Flagged', 'Suspended') DEFAULT 'Active',
    trusted_badge BOOLEAN DEFAULT FALSE,
    registered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_kombi_route FOREIGN KEY (route_id) REFERENCES routes(route_id)
);

CREATE TABLE IF NOT EXISTS reports (
    report_id INT AUTO_INCREMENT PRIMARY KEY,
    kombi_id INT NOT NULL,
    reported_fare DECIMAL(6,2) NOT NULL,
    official_fare DECIMAL(6,2) NOT NULL,
    overcharge_amount DECIMAL(6,2) NOT NULL,
    is_student BOOLEAN DEFAULT FALSE,
    report_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    status ENUM('Pending', 'Verified', 'Dismissed') DEFAULT 'Pending',
    notes TEXT,
    CONSTRAINT fk_report_kombi FOREIGN KEY (kombi_id) REFERENCES kombis(kombi_id)
);

CREATE TABLE IF NOT EXISTS fare_predictions (
    prediction_id INT AUTO_INCREMENT PRIMARY KEY,
    kombi_id INT NOT NULL,
    risk_score DECIMAL(5,2) NOT NULL,
    risk_level ENUM('Low', 'Medium', 'High') NOT NULL,
    generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_pred_kombi FOREIGN KEY (kombi_id) REFERENCES kombis(kombi_id)
);

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'authority') DEFAULT 'authority',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Seed data
INSERT INTO routes (route_name, origin, destination, official_fare, student_fare) VALUES
('Harare CBD - Chitungwiza', 'Harare CBD', 'Chitungwiza', 1.50, 0.75),
('Harare CBD - Epworth', 'Harare CBD', 'Epworth', 1.00, 0.50),
('Harare CBD - Budiriro', 'Harare CBD', 'Budiriro', 0.80, 0.40),
('Harare CBD - Mbare', 'Harare CBD', 'Mbare', 0.50, 0.25),
('Harare CBD - Glen View', 'Harare CBD', 'Glen View', 1.00, 0.50),
('Harare CBD - Kuwadzana', 'Harare CBD', 'Kuwadzana', 1.20, 0.60);

INSERT INTO kombis (registration, driver_name, route_id, status, trusted_badge) VALUES
('ABZ 1234', 'Tawanda Moyo', 1, 'Active', TRUE),
('CDX 5678', 'Farai Chikwanda', 2, 'Flagged', FALSE),
('EFG 9012', 'Blessing Mupfumi', 3, 'Active', FALSE),
('HIJ 3456', 'Tinashe Dube', 4, 'Suspended', FALSE),
('KLM 7890', 'Prosper Ncube', 5, 'Active', TRUE),
('NOP 2345', 'Simba Rusike', 6, 'Flagged', FALSE);

INSERT INTO reports (kombi_id, reported_fare, official_fare, overcharge_amount, is_student, status) VALUES
(2, 1.80, 1.00, 0.80, TRUE, 'Verified'),
(2, 2.00, 1.00, 1.00, TRUE, 'Verified'),
(4, 1.00, 0.50, 0.50, FALSE, 'Verified'),
(6, 2.00, 1.20, 0.80, TRUE, 'Pending'),
(3, 1.20, 0.80, 0.40, TRUE, 'Pending'),
(2, 1.50, 1.00, 0.50, TRUE, 'Verified');
