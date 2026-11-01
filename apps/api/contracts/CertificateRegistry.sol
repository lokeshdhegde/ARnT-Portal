// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

contract CertificateRegistry {
    enum CertificateType { FirstParty, ThirdParty }

    // No personal data on-chain: names, courses and student IDs stay in MongoDB.
    // certHash is the SHA-256 over those details, so any change to them is still detected.
    struct Certificate {
        bytes32 certHash;
        address issuer;
        address studentWallet;
        string platform;
        string ipfsCID;
        uint256 issuedAt;
        uint8 verdict; // 0=unverified, 1=verified, 2=suspicious, 3=fake
        CertificateType certType;
        bool isRevoked;
    }

    address public owner;

    mapping(bytes32 => Certificate) public certificates;
    mapping(address => bool) public authorizedIssuers;
    mapping(address => bytes32[]) public studentCertificates;
    mapping(bytes32 => bool) public hashExists;

    event CertificateIssued(bytes32 indexed hash, address indexed issuer, CertificateType certType, uint256 timestamp);
    event CertificateVerified(bytes32 indexed hash, address indexed verifier, uint8 verdict, uint256 timestamp);
    event CertificateRevoked(bytes32 indexed hash, address indexed issuer, uint256 timestamp);
    event IssuerRegistered(address indexed issuer, string institutionName, uint256 timestamp);

    modifier onlyOwner() {
        require(msg.sender == owner, "Only owner can perform this action");
        _;
    }

    modifier onlyAuthorizedIssuer() {
        require(authorizedIssuers[msg.sender] || msg.sender == owner, "Only authorized issuer can perform this action");
        _;
    }

    constructor() {
        owner = msg.sender;
        authorizedIssuers[msg.sender] = true; // The owner is also an authorized issuer (e.g. system backend)
    }

    function registerIssuer(address _issuer, string memory _institutionName) public onlyOwner {
        authorizedIssuers[_issuer] = true;
        emit IssuerRegistered(_issuer, _institutionName, block.timestamp);
    }

    function issueCertificate(
        bytes32 _hash,
        address _studentWallet,
        string memory _ipfsCID
    ) public onlyAuthorizedIssuer {
        require(!hashExists[_hash], "Certificate hash already exists");

        certificates[_hash] = Certificate({
            certHash: _hash,
            issuer: msg.sender,
            studentWallet: _studentWallet,
            platform: "first_party_institution",
            ipfsCID: _ipfsCID,
            issuedAt: block.timestamp,
            verdict: 1, // Verified by default as it is first party
            certType: CertificateType.FirstParty,
            isRevoked: false
        });

        hashExists[_hash] = true;

        if (_studentWallet != address(0)) {
            studentCertificates[_studentWallet].push(_hash);
        }

        emit CertificateIssued(_hash, msg.sender, CertificateType.FirstParty, block.timestamp);
    }

    function logThirdPartyCertificate(
        bytes32 _hash,
        address _studentWallet,
        string memory _platform,
        string memory _ipfsCID,
        uint8 _verdict
    ) public onlyAuthorizedIssuer {
        require(!hashExists[_hash], "Certificate hash already exists");

        certificates[_hash] = Certificate({
            certHash: _hash,
            issuer: msg.sender, // Backend system wallet
            studentWallet: _studentWallet,
            platform: _platform,
            ipfsCID: _ipfsCID,
            issuedAt: block.timestamp,
            verdict: _verdict,
            certType: CertificateType.ThirdParty,
            isRevoked: false
        });

        hashExists[_hash] = true;

        if (_studentWallet != address(0)) {
            studentCertificates[_studentWallet].push(_hash);
        }

        emit CertificateIssued(_hash, msg.sender, CertificateType.ThirdParty, block.timestamp);
        emit CertificateVerified(_hash, msg.sender, _verdict, block.timestamp);
    }

    function revokeCertificate(bytes32 _hash) public onlyAuthorizedIssuer {
        require(hashExists[_hash], "Certificate does not exist");
        require(certificates[_hash].issuer == msg.sender || msg.sender == owner, "Only the original issuer can revoke");
        require(!certificates[_hash].isRevoked, "Certificate is already revoked");

        certificates[_hash].isRevoked = true;
        emit CertificateRevoked(_hash, msg.sender, block.timestamp);
    }

    function verifyCertificate(bytes32 _hash) public view returns (
        bool exists,
        bool isRevoked,
        uint8 verdict,
        CertificateType certType,
        string memory platform,
        uint256 issuedAt
    ) {
        if (!hashExists[_hash]) {
            return (false, false, 0, CertificateType.FirstParty, "", 0);
        }

        Certificate memory cert = certificates[_hash];
        return (true, cert.isRevoked, cert.verdict, cert.certType, cert.platform, cert.issuedAt);
    }
}
